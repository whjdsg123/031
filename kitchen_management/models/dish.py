from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from database import Base

class Dish(Base):
    __tablename__ = 'dishes'
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, index=True)
    category = Column(String(50), default='热菜')  # 热菜、凉菜、汤、主食等
    price = Column(Float, default=0.0)
    prep_time = Column(Integer, default=15)  # 预计备餐时间（分钟）
    cook_time = Column(Integer, default=20)  # 预计烹饪时间（分钟）
    description = Column(String(255), default='')
    is_available = Column(Integer, default=1)  # 1: 可用, 0: 不可用
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    ingredients = relationship("DishIngredient", back_populates="dish", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<Dish {self.name} ({self.category})>"
    
    def get_total_ingredient_cost(self):
        """计算菜品的食材总成本"""
        total_cost = 0.0
        for di in self.ingredients:
            total_cost += di.ingredient.unit_price * di.quantity
        return total_cost
    
    def get_profit_margin(self):
        """计算菜品利润率"""
        if self.price <= 0:
            return 0.0
        cost = self.get_total_ingredient_cost()
        return (self.price - cost) / self.price * 100

class DishIngredient(Base):
    __tablename__ = 'dish_ingredients'
    
    id = Column(Integer, primary_key=True, index=True)
    dish_id = Column(Integer, ForeignKey('dishes.id'), nullable=False)
    ingredient_id = Column(Integer, ForeignKey('ingredients.id'), nullable=False)
    quantity = Column(Float, default=0.0)  # 用量
    notes = Column(String(100), default='')  # 备注，如"切丝"、"切片"等
    
    dish = relationship("Dish", back_populates="ingredients")
    ingredient = relationship("Ingredient")
    
    def __repr__(self):
        return f"<DishIngredient DishID={self.dish_id}, IngredientID={self.ingredient_id}, Qty={self.quantity}>"
