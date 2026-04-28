from datetime import datetime, timedelta
from typing import List, Optional, Dict
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
from models.equipment import Equipment, EquipmentBooking, EquipmentUsage
from models.user import User
from models.order import OrderItem
from config import Config

class EquipmentService:
    def __init__(self, db: Session):
        self.db = db
    
    def get_equipment_by_id(self, equipment_id: int) -> Optional[Equipment]:
        """根据ID获取设备"""
        return self.db.query(Equipment).filter(Equipment.id == equipment_id).first()
    
    def get_equipment_by_code(self, code: str) -> Optional[Equipment]:
        """根据设备编码获取设备"""
        return self.db.query(Equipment).filter(Equipment.code == code).first()
    
    def get_available_equipment(self, equipment_type: str = None, 
                                  user: User = None) -> List[Equipment]:
        """
        获取可用设备
        如果提供用户，则过滤出用户有权限使用的设备
        """
        query = self.db.query(Equipment).filter(Equipment.is_available == True)
        
        if equipment_type:
            query = query.filter(Equipment.equipment_type == equipment_type)
        
        equipments = query.all()
        
        if user:
            # 过滤出用户有权限使用的设备
            return [eq for eq in equipments if eq.can_be_used_by(user)]
        
        return equipments
    
    def create_equipment(self, name: str, equipment_type: str, code: str,
                         location: str = '', is_special: bool = False,
                         min_chef_level: str = 'junior',
                         energy_consumption_rate: float = 0.0,
                         description: str = '') -> Equipment:
        """创建设备"""
        # 检查设备编码是否已存在
        existing = self.get_equipment_by_code(code)
        if existing:
            raise ValueError(f"设备编码已存在: {code}")
        
        equipment = Equipment(
            name=name,
            equipment_type=equipment_type,
            code=code,
            location=location,
            is_special=is_special,
            min_chef_level=min_chef_level,
            energy_consumption_rate=energy_consumption_rate,
            description=description
        )
        
        self.db.add(equipment)
        self.db.commit()
        self.db.refresh(equipment)
        
        return equipment
    
    def check_availability(self, equipment_id: int, start_time: datetime,
                            end_time: datetime, exclude_booking_id: int = None) -> bool:
        """
        检查设备在指定时间段是否可用
        """
        query = self.db.query(EquipmentBooking).filter(
            EquipmentBooking.equipment_id == equipment_id,
            EquipmentBooking.status.in_(['scheduled', 'active']),
            EquipmentBooking.start_time < end_time,
            EquipmentBooking.end_time > start_time
        )
        
        if exclude_booking_id:
            query = query.filter(EquipmentBooking.id != exclude_booking_id)
        
        conflicting_bookings = query.count()
        return conflicting_bookings == 0
    
    def create_booking(self, equipment_id: int, user_id: int,
                        start_time: datetime, end_time: datetime,
                        order_item_id: int = None, notes: str = '') -> EquipmentBooking:
        """
        创建设备预约
        按厨师级别分级预约专用灶台或烤箱
        """
        # 验证设备
        equipment = self.get_equipment_by_id(equipment_id)
        if not equipment:
            raise ValueError(f"设备不存在: {equipment_id}")
        
        # 验证用户
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            raise ValueError(f"用户不存在: {user_id}")
        
        # 检查用户权限
        if not equipment.can_be_used_by(user):
            if equipment.is_special:
                raise ValueError(f"您没有权限使用专用设备: {equipment.name}")
            raise ValueError(f"您的级别不够使用此设备: {equipment.name}")
        
        # 验证时间
        if start_time >= end_time:
            raise ValueError("开始时间必须早于结束时间")
        
        duration_minutes = int((end_time - start_time).total_seconds() / 60)
        
        if duration_minutes < Config.EQUIPMENT_MIN_BOOKING_TIME:
            raise ValueError(
                f"预约时间不能少于 {Config.EQUIPMENT_MIN_BOOKING_TIME} 分钟"
            )
        
        if duration_minutes > Config.EQUIPMENT_MAX_BOOKING_TIME:
            raise ValueError(
                f"预约时间不能超过 {Config.EQUIPMENT_MAX_BOOKING_TIME} 分钟"
            )
        
        # 检查可用性
        if not self.check_availability(equipment_id, start_time, end_time):
            raise ValueError(f"设备在指定时间段已被预约")
        
        # 如果是专用设备，检查是否有更高优先级的预约请求
        if equipment.is_special:
            # 这里可以实现更复杂的优先级逻辑
            pass
        
        booking = EquipmentBooking(
            equipment_id=equipment_id,
            user_id=user_id,
            order_item_id=order_item_id,
            booking_date=start_time.date(),
            start_time=start_time,
            end_time=end_time,
            status='scheduled',
            priority=user.get_equipment_priority(),
            notes=notes
        )
        
        self.db.add(booking)
        self.db.commit()
        self.db.refresh(booking)
        
        return booking
    
    def cancel_booking(self, booking_id: int, user_id: int, 
                        reason: str = '') -> EquipmentBooking:
        """
        取消预约
        """
        booking = self.db.query(EquipmentBooking).filter(
            EquipmentBooking.id == booking_id
        ).first()
        
        if not booking:
            raise ValueError(f"预约不存在: {booking_id}")
        
        if booking.status not in ['scheduled']:
            raise ValueError(f"预约状态不允许取消: {booking.status}")
        
        # 检查权限：只有预约者或更高权限的人可以取消
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            raise ValueError(f"用户不存在: {user_id}")
        
        if booking.user_id != user_id and not user.has_chef_priority('head'):
            raise ValueError("您没有权限取消此预约")
        
        booking.status = 'cancelled'
        if reason:
            booking.notes = (booking.notes or '') + f'\n取消原因: {reason}'
        
        self.db.commit()
        self.db.refresh(booking)
        
        return booking
    
    def start_usage(self, equipment_code: str, user_id: int,
                    booking_id: int = None, order_item_id: int = None) -> EquipmentUsage:
        """
        扫码点火，开始使用设备
        """
        # 验证设备
        equipment = self.get_equipment_by_code(equipment_code)
        if not equipment:
            raise ValueError(f"设备编码无效: {equipment_code}")
        
        if not equipment.is_available:
            raise ValueError(f"设备当前不可用: {equipment.name}")
        
        # 验证用户
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            raise ValueError(f"用户不存在: {user_id}")
        
        # 检查用户权限
        if not equipment.can_be_used_by(user):
            raise ValueError(f"您没有权限使用此设备: {equipment.name}")
        
        # 如果有预约，验证预约
        booking = None
        if booking_id:
            booking = self.db.query(EquipmentBooking).filter(
                EquipmentBooking.id == booking_id
            ).first()
            
            if not booking:
                raise ValueError(f"预约不存在: {booking_id}")
            
            if booking.equipment_id != equipment.id:
                raise ValueError("预约与设备不匹配")
            
            if booking.status != 'scheduled':
                raise ValueError(f"预约状态无效: {booking.status}")
            
            # 检查预约时间是否匹配当前时间（允许±15分钟）
            now = datetime.utcnow()
            time_window = timedelta(minutes=15)
            
            if now < booking.start_time - time_window:
                raise ValueError("预约时间尚未开始")
            
            if now > booking.end_time + time_window:
                raise ValueError("预约时间已过期")
            
            # 更新预约状态
            booking.status = 'active'
        
        # 创建设备使用记录
        usage = EquipmentUsage(
            equipment_id=equipment.id,
            booking_id=booking_id,
            user_id=user_id,
            order_item_id=order_item_id,
            scan_code=equipment_code,
            start_time=datetime.utcnow(),
            status='active'
        )
        
        self.db.add(usage)
        self.db.commit()
        self.db.refresh(usage)
        
        return usage
    
    def end_usage(self, usage_id: int) -> EquipmentUsage:
        """
        结束使用设备
        """
        usage = self.db.query(EquipmentUsage).filter(
            EquipmentUsage.id == usage_id
        ).first()
        
        if not usage:
            raise ValueError(f"使用记录不存在: {usage_id}")
        
        if usage.end_time:
            raise ValueError("使用记录已结束")
        
        # 更新使用记录
        usage.end_time = datetime.utcnow()
        usage.calculate_duration()
        usage.calculate_energy_consumption()
        
        # 如果关联了预约，更新预约状态
        if usage.booking_id:
            booking = self.db.query(EquipmentBooking).filter(
                EquipmentBooking.id == usage.booking_id
            ).first()
            if booking:
                booking.status = 'completed'
        
        self.db.commit()
        self.db.refresh(usage)
        
        return usage
    
    def get_equipment_bookings(self, equipment_id: int, 
                                 start_date: datetime = None,
                                 end_date: datetime = None) -> List[EquipmentBooking]:
        """
        获取设备的预约记录
        """
        query = self.db.query(EquipmentBooking).filter(
            EquipmentBooking.equipment_id == equipment_id
        )
        
        if start_date:
            query = query.filter(EquipmentBooking.start_time >= start_date)
        if end_date:
            query = query.filter(EquipmentBooking.end_time <= end_date)
        
        return query.order_by(EquipmentBooking.start_time.desc()).all()
    
    def get_user_bookings(self, user_id: int, 
                           status: str = None) -> List[EquipmentBooking]:
        """
        获取用户的预约记录
        """
        query = self.db.query(EquipmentBooking).filter(
            EquipmentBooking.user_id == user_id
        )
        
        if status:
            query = query.filter(EquipmentBooking.status == status)
        
        return query.order_by(EquipmentBooking.start_time.desc()).all()
    
    def get_equipment_usages(self, equipment_id: int,
                              start_date: datetime = None,
                              end_date: datetime = None) -> List[EquipmentUsage]:
        """
        获取设备的使用记录
        """
        query = self.db.query(EquipmentUsage).filter(
            EquipmentUsage.equipment_id == equipment_id
        )
        
        if start_date:
            query = query.filter(EquipmentUsage.start_time >= start_date)
        if end_date:
            query = query.filter(EquipmentUsage.start_time <= end_date)
        
        return query.order_by(EquipmentUsage.start_time.desc()).all()
    
    def get_equipment_status(self, equipment_id: int) -> Dict:
        """
        获取设备当前状态
        """
        equipment = self.get_equipment_by_id(equipment_id)
        if not equipment:
            return {'error': '设备不存在'}
        
        # 检查是否有正在进行的使用
        active_usage = self.db.query(EquipmentUsage).filter(
            EquipmentUsage.equipment_id == equipment_id,
            EquipmentUsage.end_time == None
        ).first()
        
        # 检查是否有正在进行的预约
        active_booking = self.db.query(EquipmentBooking).filter(
            EquipmentBooking.equipment_id == equipment_id,
            EquipmentBooking.status == 'active'
        ).first()
        
        # 获取今日预约
        today = datetime.utcnow().date()
        today_bookings = self.db.query(EquipmentBooking).filter(
            EquipmentBooking.equipment_id == equipment_id,
            EquipmentBooking.booking_date == today,
            EquipmentBooking.status.in_(['scheduled', 'active'])
        ).order_by(EquipmentBooking.start_time).all()
        
        return {
            'equipment_id': equipment.id,
            'name': equipment.name,
            'type': equipment.get_type_name(),
            'code': equipment.code,
            'is_available': equipment.is_available,
            'is_special': equipment.is_special,
            'min_chef_level': equipment.min_chef_level,
            'energy_rate': equipment.energy_consumption_rate,
            'is_in_use': active_usage is not None,
            'current_user': active_usage.user.full_name if active_usage else None,
            'current_booking_id': active_booking.id if active_booking else None,
            'today_bookings_count': len(today_bookings),
            'next_booking': {
                'start_time': today_bookings[0].start_time if today_bookings else None,
                'user': today_bookings[0].user.full_name if today_bookings else None
            } if today_bookings else None
        }
