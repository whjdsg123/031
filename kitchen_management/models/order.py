from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from database import Base

class Order(Base):
    __tablename__ = 'orders'
    
    id = Column(Integer, primary_key=True, index=True)
    order_number = Column(String(50), unique=True, index=True, nullable=False)
    table_number = Column(String(20), default='')  # 桌号
    customer_name = Column(String(100), default='')
    status = Column(String(20), default='pending')  # pending, preparing, cooking, ready, delivered, cancelled
    total_amount = Column(Float, default=0.0)
    discount = Column(Float, default=0.0)
    notes = Column(Text, default='')  # 订单备注
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    estimated_ready_time = Column(DateTime, nullable=True)
    
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<Order {self.order_number} ({self.status})>"
    
    def get_status_name(self):
        from config import Config
        return Config.ORDER_STATUS.get(self.status, self.status)
    
    def calculate_total(self):
        """计算订单总金额"""
        total = 0.0
        for item in self.items:
            total += item.price * item.quantity
        self.total_amount = total - self.discount
        return self.total_amount
    
    def get_estimated_prep_time(self):
        """计算预计备餐时间"""
        max_time = 0
        for item in self.items:
            if item.dish:
                item_time = item.dish.prep_time + item.dish.cook_time
                if item_time > max_time:
                    max_time = item_time
        return max_time

class OrderItem(Base):
    __tablename__ = 'order_items'
    
    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey('orders.id'), nullable=False)
    dish_id = Column(Integer, ForeignKey('dishes.id'), nullable=False)
    quantity = Column(Integer, default=1)
    price = Column(Float, default=0.0)  # 下单时的价格
    status = Column(String(20), default='pending')  # pending, preparing, cooking, ready, delivered
    special_requests = Column(Text, default='')  # 特殊要求，如"少辣"
    assigned_chef_id = Column(Integer, ForeignKey('users.id'), nullable=True)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    
    order = relationship("Order", back_populates="items")
    dish = relationship("Dish")
    assigned_chef = relationship("User")
    
    def __repr__(self):
        return f"<OrderItem OrderID={self.order_id}, DishID={self.dish_id}, Qty={self.quantity}>"
    
    def get_status_name(self):
        from config import Config
        return Config.ORDER_STATUS.get(self.status, self.status)
