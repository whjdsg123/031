from datetime import datetime, timedelta
from typing import List, Optional, Dict
from sqlalchemy.orm import Session
from models.notification import Notification, Message
from models.user import User
from models.order import Order, OrderItem
from models.inventory import Inventory
from models.budget import Budget
from models.equipment import EquipmentBooking
from config import Config

class NotificationService:
    def __init__(self, db: Session):
        self.db = db
    
    def create_notification(self, user_id: int, notification_type: str,
                            title: str, message: str, reference_type: str = '',
                            reference_id: int = None, priority: int = 1,
                            scheduled_send_time: datetime = None) -> Notification:
        """
        创建通知
        priority: 1-普通, 2-重要, 3-紧急
        """
        notification = Notification(
            user_id=user_id,
            notification_type=notification_type,
            title=title,
            message=message,
            reference_type=reference_type,
            reference_id=reference_id,
            priority=priority,
            scheduled_send_time=scheduled_send_time
        )
        
        self.db.add(notification)
        self.db.commit()
        self.db.refresh(notification)
        
        return notification
    
    def send_order_urgent_notification(self, order: Order, urgency_minutes: int = 10) -> List[Notification]:
        """
        发送催菜提醒
        当订单预计准备时间快到时，发送催菜提醒
        """
        notifications = []
        
        # 计算时间阈值
        order.estimated_ready_time = order.estimated_ready_time or (datetime.utcnow() + timedelta(minutes=30))
        time_threshold = order.estimated_ready_time - timedelta(minutes=urgency_minutes)
        
        if datetime.utcnow() >= time_threshold:
            # 查找负责该订单的厨师
            assigned_chefs = set()
            for item in order.items:
                if item.assigned_chef_id:
                    assigned_chefs.add(item.assigned_chef_id)
            
            # 发送给分配的厨师
            for chef_id in assigned_chefs:
                notification = self.create_notification(
                    user_id=chef_id,
                    notification_type='order_urgent',
                    title=f'订单 {order.order_number} 催菜提醒',
                    message=f"订单 {order.order_number}（桌号：{order.table_number}）预计{urgency_minutes}分钟内需要出餐，请加快进度！',
                    reference_type='order',
                    reference_id=order.id,
                    priority=3  # 紧急
                )
                notifications.append(notification)
            
            # 同时发送给主厨和行政总厨
            senior_chefs = self.db.query(User).filter(
                User.chef_level.in_(['head', 'executive']),
                User.is_active == True
            ).all()
            
            for chef in senior_chefs:
                if chef.id not in assigned_chefs:
                    notification = self.create_notification(
                        user_id=chef.id,
                        notification_type='order_urgent',
                        title=f'订单 {order.order_number} 催菜提醒',
                        message=f"订单 {order.order_number}（桌号：{order.table_number}）预计{urgency_minutes}分钟内需要出餐。",
                        reference_type='order',
                        reference_id=order.id,
                        priority=2  # 重要
                    )
                    notifications.append(notification)
        
        return notifications
    
    def send_low_stock_notification(self, inventory: Inventory) -> List[Notification]:
        """
        发送食材预警（低库存）
        """
        notifications = []
        
        # 获取所有需要接收库存预警的用户（采购、主厨、行政总厨）
        users = self.db.query(User).filter(
            User.is_active == True
        ).all()
        
        # 这里可以根据角色过滤，暂时发送给所有用户
        # 实际应用中可以根据用户角色配置
        
        for user in users:
            notification = self.create_notification(
                user_id=user.id,
                notification_type='stock_low',
                title=f'食材库存预警：{inventory.ingredient.name}',
                message=f"食材 {inventory.ingredient.name}（{inventory.ingredient.category}）库存不足。"
                       f"当前库存：{inventory.current_quantity} {inventory.ingredient.unit}，"
                       f"最低库存：{inventory.min_quantity} {inventory.ingredient.unit}。请及时采购！",
                reference_type='ingredient',
                reference_id=inventory.ingredient_id,
                priority=2  # 重要
            )
            notifications.append(notification)
        
        return notifications
    
    def send_budget_warning_notification(self, budget: Budget) -> List[Notification]:
        """
        发送预算预警
        """
        notifications = []
        
        usage_percentage = budget.get_usage_percentage()
        
        # 发送给行政总厨
        executive_chefs = self.db.query(User).filter(
            User.chef_level == 'executive',
            User.is_active == True
        ).all()
        
        for chef in executive_chefs:
            notification = self.create_notification(
                user_id=chef.id,
                notification_type='budget_warning',
                title=f'预算预警：{budget.category}',
                message=f"【{budget.category}】类别今日预算使用已达 {usage_percentage:.1f}%。"
                       f"分配预算：{budget.daily_allocated:.2f}元，"
                       f"已使用：{budget.daily_used:.2f}元，"
                       f"剩余可用：{budget.get_available_budget():.2f}元。",
                reference_type='budget',
                reference_id=budget.id,
                priority=2  # 重要
            )
            notifications.append(notification)
        
        return notifications
    
    def send_new_dish_review_notification(self, proposal, is_new: bool = True) -> List[Notification]:
        """
        发送新菜审核通知
        """
        notifications = []
        
        # 发送给行政总厨
        executive_chefs = self.db.query(User).filter(
            User.chef_level == 'executive',
            User.is_active == True
        ).all()
        
        action = "提交" if is_new else "更新"
        
        for chef in executive_chefs:
            notification = self.create_notification(
                user_id=chef.id,
                notification_type='new_dish_review',
                title=f'新菜{action}待审核：{proposal.name}',
                message=f"厨师 {proposal.submitter.full_name} {action}了新菜提案【{proposal.name}】。"
                       f"类别：{proposal.category}，建议价格：{proposal.suggested_price:.2f}元。"
                       f"查重相似度：{proposal.similarity_score:.0%}。请及时审核！",
                reference_type='new_dish',
                reference_id=proposal.id,
                priority=1  # 普通
            )
            notifications.append(notification)
        
        return notifications
    
    def send_equipment_reminder(self, booking: EquipmentBooking, 
                                   minutes_before: int = 15) -> Optional[Notification]:
        """
        发送设备预约提醒
        """
        reminder_time = booking.start_time - timedelta(minutes=minutes_before)
        
        if datetime.utcnow() >= reminder_time:
            notification = self.create_notification(
                user_id=booking.user_id,
                notification_type='equipment_reminder',
                title=f'设备预约提醒：{booking.equipment.name}',
                message=f"您预约的【{booking.equipment.name}】将于 {booking.start_time.strftime('%H:%M')} 开始使用，"
                       f"请准时前往 {booking.equipment.location}。预约时长：{booking.get_duration_minutes()}分钟。",
                reference_type='equipment',
                reference_id=booking.equipment_id,
                priority=1,
                scheduled_send_time=reminder_time
            )
            return notification
        
        return None
    
    def send_meal_prep_deadline_notification(self, order: Order, 
                                                minutes_before: int = 30) -> List[Notification]:
        """
        发送备餐截止提醒
        """
        notifications = []
        
        if not order.estimated_ready_time:
            return notifications
        
        deadline_time = order.estimated_ready_time - timedelta(minutes=minutes_before)
        
        if datetime.utcnow() >= deadline_time:
            # 查找负责该订单的厨师
            for item in order.items:
                if item.assigned_chef_id and item.status in ['pending', 'preparing']:
                    notification = self.create_notification(
                        user_id=item.assigned_chef_id,
                        notification_type='meal_prep_deadline',
                        title=f'备餐截止提醒：订单 {order.order_number}',
                        message=f"订单 {order.order_number} 的菜品【{item.dish.name}】需要在 {minutes_before} 分钟内完成备餐。"
                               f"预计出餐时间：{order.estimated_ready_time.strftime('%H:%M')}。",
                        reference_type='order_item',
                        reference_id=item.id,
                        priority=2  # 重要
                    )
                    notifications.append(notification)
        
        return notifications
    
    def get_user_notifications(self, user_id: int, is_read: bool = None,
                                limit: int = 50) -> List[Notification]:
        """
        获取用户的通知
        """
        query = self.db.query(Notification).filter(
            Notification.user_id == user_id
        )
        
        if is_read is not None:
            query = query.filter(Notification.is_read == is_read)
        
        return query.order_by(Notification.created_at.desc()).limit(limit).all()
    
    def get_unread_count(self, user_id: int) -> int:
        """
        获取用户未读通知数量
        """
        return self.db.query(Notification).filter(
            Notification.user_id == user_id,
            Notification.is_read == False
        ).count()
    
    def mark_notification_as_read(self, notification_id: int, user_id: int) -> bool:
        """
        标记通知为已读
        """
        notification = self.db.query(Notification).filter(
            Notification.id == notification_id,
            Notification.user_id == user_id
        ).first()
        
        if notification:
            notification.mark_as_read()
            self.db.commit()
            return True
        
        return False
    
    def mark_all_as_read(self, user_id: int) -> int:
        """
        标记所有通知为已读
        """
        notifications = self.db.query(Notification).filter(
            Notification.user_id == user_id,
            Notification.is_read == False
        ).all()
        
        count = 0
        for notification in notifications:
            notification.mark_as_read()
            count += 1
        
        self.db.commit()
        return count
    
    def send_message(self, sender_id: int, recipient_id: int,
                      subject: str, content: str,
                      reference_type: str = '', reference_id: int = None) -> Message:
        """
        发送站内信
        """
        # 验证发送者和接收者
        sender = self.db.query(User).filter(User.id == sender_id).first()
        recipient = self.db.query(User).filter(User.id == recipient_id).first()
        
        if not sender or not recipient:
            raise ValueError("发送者或接收者不存在")
        
        message = Message(
            sender_id=sender_id,
            recipient_id=recipient_id,
            subject=subject,
            content=content,
            reference_type=reference_type,
            reference_id=reference_id
        )
        
        self.db.add(message)
        self.db.commit()
        self.db.refresh(message)
        
        # 同时创建通知
        self.create_notification(
            user_id=recipient_id,
            notification_type='internal_message',
            title=f'新消息：{subject}',
            message=f"您收到来自 {sender.full_name} 的新消息：{subject}",
            reference_type='message',
            reference_id=message.id,
            priority=1
        )
        
        return message
    
    def get_user_messages(self, user_id: int, is_read: bool = None,
                          limit: int = 50) -> List[Message]:
        """
        获取用户的站内信
        """
        query = self.db.query(Message).filter(
            Message.recipient_id == user_id
        )
        
        if is_read is not None:
            query = query.filter(Message.is_read == is_read)
        
        return query.order_by(Message.created_at.desc()).limit(limit).all()
    
    def get_sent_messages(self, user_id: int, limit: int = 50) -> List[Message]:
        """
        获取用户发送的消息
        """
        return self.db.query(Message).filter(
            Message.sender_id == user_id
        ).order_by(Message.created_at.desc()).limit(limit).all()
    
    def mark_message_as_read(self, message_id: int, user_id: int) -> bool:
        """
        标记消息为已读
        """
        message = self.db.query(Message).filter(
            Message.id == message_id,
            Message.recipient_id == user_id
        ).first()
        
        if message:
            message.mark_as_read()
            self.db.commit()
            return True
        
        return False
