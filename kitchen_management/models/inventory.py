from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from database import Base

class Inventory(Base):
    __tablename__ = 'inventory'
    
    id = Column(Integer, primary_key=True, index=True)
    ingredient_id = Column(Integer, ForeignKey('ingredients.id'), nullable=False, unique=True)
    current_quantity = Column(Float, default=0.0)
    min_quantity = Column(Float, default=10.0)  # 最低库存
    last_purchase_date = Column(DateTime, nullable=True)
    last_updated = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    ingredient = relationship("Ingredient")
    
    def __repr__(self):
        return f"<Inventory IngredientID={self.ingredient_id}, Qty={self.current_quantity}>"
    
    def is_low_stock(self):
        """检查是否低库存"""
        return self.current_quantity <= self.min_quantity
    
    def can_fulfill_request(self, quantity):
        """检查是否能满足领料需求"""
        return self.current_quantity >= quantity

class InventoryTransaction(Base):
    __tablename__ = 'inventory_transactions'
    
    id = Column(Integer, primary_key=True, index=True)
    ingredient_id = Column(Integer, ForeignKey('ingredients.id'), nullable=False)
    transaction_type = Column(String(20), nullable=False)  # purchase, usage, waste, adjustment
    quantity = Column(Float, default=0.0)  # 正数为入库，负数为出库
    previous_quantity = Column(Float, default=0.0)
    new_quantity = Column(Float, default=0.0)
    unit_price = Column(Float, default=0.0)  # 单价（用于采购）
    total_cost = Column(Float, default=0.0)  # 总成本
    reference_type = Column(String(50), default='')  # 关联类型：order, purchase, adjustment
    reference_id = Column(Integer, nullable=True)  # 关联ID
    operator_id = Column(Integer, ForeignKey('users.id'), nullable=True)
    notes = Column(Text, default='')
    created_at = Column(DateTime, default=datetime.utcnow)
    
    ingredient = relationship("Ingredient")
    operator = relationship("User")
    
    def __repr__(self):
        return f"<InventoryTransaction Type={self.transaction_type}, Qty={self.quantity}>"
