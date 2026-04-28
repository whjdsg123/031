from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime
from database import Base

class Ingredient(Base):
    __tablename__ = 'ingredients'
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, index=True)
    category = Column(String(50), default='蔬菜')  # 蔬菜、肉类、海鲜、调料等
    unit = Column(String(20), default='kg')  # 单位：kg, g, 个, 升等
    unit_price = Column(Float, default=0.0)  # 单位价格
    min_stock = Column(Float, default=10.0)  # 最低库存预警值
    supplier = Column(String(100), default='')
    description = Column(String(255), default='')
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f"<Ingredient {self.name} ({self.unit})>"
