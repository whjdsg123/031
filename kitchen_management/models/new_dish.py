from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from database import Base

class NewDishProposal(Base):
    __tablename__ = 'new_dish_proposals'
    
    id = Column(Integer, primary_key=True, index=True)
    proposal_number = Column(String(50), unique=True, index=True, nullable=False)
    name = Column(String(100), nullable=False, index=True)
    category = Column(String(50), default='热菜')
    suggested_price = Column(Float, default=0.0)
    prep_time = Column(Integer, default=15)  # 预计备餐时间（分钟）
    cook_time = Column(Integer, default=20)  # 预计烹饪时间（分钟）
    description = Column(Text, default='')
    cooking_method = Column(Text, default='')  # 烹饪方法
    presentation = Column(Text, default='')  # 装盘建议
    submitter_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    status = Column(String(20), default='draft')  # draft, submitted, reviewing, approved, rejected
    reviewer_id = Column(Integer, ForeignKey('users.id'), nullable=True)
    review_comments = Column(Text, default='')
    similarity_score = Column(Float, default=0.0)  # 相似度评分（用于查重）
    duplicate_check_result = Column(Text, default='')  # 查重结果详情
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    submitted_at = Column(DateTime, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    
    ingredients = relationship("NewDishIngredient", back_populates="proposal", cascade="all, delete-orphan")
    submitter = relationship("User", foreign_keys=[submitter_id])
    reviewer = relationship("User", foreign_keys=[reviewer_id])
    
    def __repr__(self):
        return f"<NewDishProposal {self.name} ({self.status})>"
    
    def get_status_name(self):
        from config import Config
        return Config.NEW_DISH_STATUS.get(self.status, self.status)
    
    def get_estimated_cost(self):
        """计算预估食材成本"""
        total_cost = 0.0
        for ing in self.ingredients:
            if ing.ingredient:
                total_cost += ing.ingredient.unit_price * ing.quantity
        return total_cost
    
    def get_suggested_profit_margin(self):
        """计算建议利润率"""
        if self.suggested_price <= 0:
            return 0.0
        cost = self.get_estimated_cost()
        return (self.suggested_price - cost) / self.suggested_price * 100

class NewDishIngredient(Base):
    __tablename__ = 'new_dish_ingredients'
    
    id = Column(Integer, primary_key=True, index=True)
    proposal_id = Column(Integer, ForeignKey('new_dish_proposals.id'), nullable=False)
    ingredient_id = Column(Integer, ForeignKey('ingredients.id'), nullable=False)
    quantity = Column(Float, default=0.0)
    notes = Column(String(100), default='')
    
    proposal = relationship("NewDishProposal", back_populates="ingredients")
    ingredient = relationship("Ingredient")
    
    def __repr__(self):
        return f"<NewDishIngredient ProposalID={self.proposal_id}, IngredientID={self.ingredient_id}>"
