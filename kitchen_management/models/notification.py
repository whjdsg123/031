from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text, Boolean
from sqlalchemy.orm import relationship
from database import Base

class Notification(Base):
    __tablename__ = 'notifications'
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    notification_type = Column(String(50), nullable=False)  # order_urgent, stock_low, budget_warning, new_dish_review, equipment_reminder
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    reference_type = Column(String(50), default='')  # order, ingredient, budget, new_dish, equipment
    reference_id = Column(Integer, nullable=True)
    is_read = Column(Boolean, default=False)
    priority = Column(Integer, default=1)  # 1: 普通, 2: 重要, 3: 紧急
    email_sent = Column(Boolean, default=False)
    sms_sent = Column(Boolean, default=False)
    scheduled_send_time = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    read_at = Column(DateTime, nullable=True)
    
    user = relationship("User")
    
    def __repr__(self):
        return f"<Notification UserID={self.user_id}, Type={self.notification_type}>"
    
    def mark_as_read(self):
        """标记为已读"""
        self.is_read = True
        self.read_at = datetime.utcnow()
        return True
    
    def is_urgent(self):
        """检查是否为紧急通知"""
        return self.priority >= 3

class Message(Base):
    __tablename__ = 'messages'
    
    id = Column(Integer, primary_key=True, index=True)
    sender_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    recipient_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    subject = Column(String(200), default='')
    content = Column(Text, nullable=False)
    reference_type = Column(String(50), default='')
    reference_id = Column(Integer, nullable=True)
    is_read = Column(Boolean, default=False)
    parent_message_id = Column(Integer, ForeignKey('messages.id'), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    read_at = Column(DateTime, nullable=True)
    
    sender = relationship("User", foreign_keys=[sender_id])
    recipient = relationship("User", foreign_keys=[recipient_id])
    parent_message = relationship("Message", remote_side=[id])
    
    def __repr__(self):
        return f"<Message From={self.sender_id}, To={self.recipient_id}>"
    
    def mark_as_read(self):
        """标记为已读"""
        self.is_read = True
        self.read_at = datetime.utcnow()
        return True
