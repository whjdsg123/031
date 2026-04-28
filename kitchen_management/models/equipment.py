from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Text, Boolean
from sqlalchemy.orm import relationship
from database import Base

class Equipment(Base):
    __tablename__ = 'equipment'
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    equipment_type = Column(String(20), nullable=False)  # stove, oven, fryer, grill
    code = Column(String(50), unique=True, index=True, nullable=False)  # 设备编码（用于扫码）
    location = Column(String(100), default='')
    is_special = Column(Boolean, default=False)  # 是否为专用设备
    min_chef_level = Column(String(20), default='junior')  # 最低使用级别
    is_available = Column(Boolean, default=True)
    energy_consumption_rate = Column(Float, default=0.0)  # 能耗速率（单位/分钟）
    description = Column(Text, default='')
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    bookings = relationship("EquipmentBooking", back_populates="equipment")
    usages = relationship("EquipmentUsage", back_populates="equipment")
    
    def __repr__(self):
        return f"<Equipment {self.name} ({self.equipment_type})>"
    
    def get_type_name(self):
        from config import Config
        return Config.EQUIPMENT_TYPES.get(self.equipment_type, self.equipment_type)
    
    def can_be_used_by(self, user):
        """检查用户是否有权限使用此设备"""
        if not self.is_available:
            return False
        if self.is_special and not user.can_book_special_equipment():
            return False
        return user.has_chef_priority(self.min_chef_level)

class EquipmentBooking(Base):
    __tablename__ = 'equipment_bookings'
    
    id = Column(Integer, primary_key=True, index=True)
    equipment_id = Column(Integer, ForeignKey('equipment.id'), nullable=False)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    order_item_id = Column(Integer, ForeignKey('order_items.id'), nullable=True)
    booking_date = Column(DateTime, nullable=False)
    start_time = Column(DateTime, nullable=False)
    end_time = Column(DateTime, nullable=False)
    status = Column(String(20), default='scheduled')  # scheduled, active, completed, cancelled
    priority = Column(Integer, default=1)  # 优先级（根据厨师级别）
    notes = Column(Text, default='')
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    equipment = relationship("Equipment", back_populates="bookings")
    user = relationship("User")
    order_item = relationship("OrderItem")
    
    def __repr__(self):
        return f"<EquipmentBooking EquipmentID={self.equipment_id}, UserID={self.user_id}>"
    
    def get_duration_minutes(self):
        """获取预约时长（分钟）"""
        delta = self.end_time - self.start_time
        return int(delta.total_seconds() / 60)

class EquipmentUsage(Base):
    __tablename__ = 'equipment_usages'
    
    id = Column(Integer, primary_key=True, index=True)
    equipment_id = Column(Integer, ForeignKey('equipment.id'), nullable=False)
    booking_id = Column(Integer, ForeignKey('equipment_bookings.id'), nullable=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    order_item_id = Column(Integer, ForeignKey('order_items.id'), nullable=True)
    scan_code = Column(String(50), nullable=False)  # 扫码点火时的扫码结果
    start_time = Column(DateTime, default=datetime.utcnow)
    end_time = Column(DateTime, nullable=True)
    duration_minutes = Column(Integer, default=0)
    energy_consumed = Column(Float, default=0.0)  # 消耗的能源
    notes = Column(Text, default='')
    created_at = Column(DateTime, default=datetime.utcnow)
    
    equipment = relationship("Equipment", back_populates="usages")
    booking = relationship("EquipmentBooking")
    user = relationship("User")
    order_item = relationship("OrderItem")
    
    def __repr__(self):
        return f"<EquipmentUsage EquipmentID={self.equipment_id}, Duration={self.duration_minutes}min>"
    
    def calculate_duration(self):
        """计算使用时长"""
        if self.end_time and self.start_time:
            delta = self.end_time - self.start_time
            self.duration_minutes = int(delta.total_seconds() / 60)
            return self.duration_minutes
        return 0
    
    def calculate_energy_consumption(self):
        """计算能源消耗"""
        if self.equipment and self.duration_minutes > 0:
            self.energy_consumed = self.equipment.energy_consumption_rate * self.duration_minutes
            return self.energy_consumed
        return 0.0
