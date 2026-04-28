from datetime import datetime, date
from sqlalchemy import Column, Integer, String, Float, DateTime, Date, ForeignKey, Text
from sqlalchemy.orm import relationship
from database import Base

class Budget(Base):
    __tablename__ = 'budgets'
    
    id = Column(Integer, primary_key=True, index=True)
    category = Column(String(50), nullable=False, index=True)  # 菜品类别：热菜、凉菜、汤、主食等
    budget_date = Column(Date, nullable=False, index=True)  # 预算日期
    daily_allocated = Column(Float, default=0.0)  # 每日分配预算
    daily_frozen = Column(Float, default=0.0)  # 已冻结预算（用于已下单但未领料）
    daily_used = Column(Float, default=0.0)  # 已使用预算
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    transactions = relationship("BudgetTransaction", back_populates="budget", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<Budget Category={self.category}, Date={self.budget_date}>"
    
    def get_available_budget(self):
        """获取可用预算"""
        return self.daily_allocated - self.daily_frozen - self.daily_used
    
    def get_usage_percentage(self):
        """获取预算使用百分比"""
        if self.daily_allocated <= 0:
            return 0.0
        return (self.daily_used / self.daily_allocated) * 100
    
    def is_over_budget(self, amount):
        """检查是否超出预算"""
        available = self.get_available_budget()
        return amount > available
    
    def freeze_budget(self, amount):
        """冻结预算"""
        if self.is_over_budget(amount):
            raise ValueError(f"预算不足，可用预算: {self.get_available_budget()}, 申请金额: {amount}")
        self.daily_frozen += amount
        return True
    
    def unfreeze_budget(self, amount):
        """解冻预算"""
        self.daily_frozen = max(0, self.daily_frozen - amount)
        return True
    
    def use_budget(self, amount):
        """使用预算（从冻结转为使用）"""
        if amount > self.daily_frozen:
            raise ValueError(f"冻结预算不足，冻结金额: {self.daily_frozen}, 使用金额: {amount}")
        self.daily_frozen -= amount
        self.daily_used += amount
        return True

class BudgetTransaction(Base):
    __tablename__ = 'budget_transactions'
    
    id = Column(Integer, primary_key=True, index=True)
    budget_id = Column(Integer, ForeignKey('budgets.id'), nullable=False)
    transaction_type = Column(String(20), nullable=False)  # allocate, freeze, unfreeze, use, adjustment
    amount = Column(Float, default=0.0)
    previous_frozen = Column(Float, default=0.0)
    previous_used = Column(Float, default=0.0)
    new_frozen = Column(Float, default=0.0)
    new_used = Column(Float, default=0.0)
    reference_type = Column(String(50), default='')  # order, purchase, adjustment
    reference_id = Column(Integer, nullable=True)
    operator_id = Column(Integer, ForeignKey('users.id'), nullable=True)
    notes = Column(Text, default='')
    created_at = Column(DateTime, default=datetime.utcnow)
    
    budget = relationship("Budget", back_populates="transactions")
    operator = relationship("User")
    
    def __repr__(self):
        return f"<BudgetTransaction Type={self.transaction_type}, Amount={self.amount}>"
