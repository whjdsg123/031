from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime
from database import Base

class User(Base):
    __tablename__ = 'users'
    
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    password_hash = Column(String(256), nullable=False)
    email = Column(String(100), unique=True, index=True)
    full_name = Column(String(100), nullable=False)
    chef_level = Column(String(20), default='junior')  # junior, senior, head, executive
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f"<User {self.username} ({self.full_name})>"
    
    def has_chef_priority(self, level):
        priority_order = ['junior', 'senior', 'head', 'executive']
        return priority_order.index(self.chef_level) >= priority_order.index(level)
    
    def can_book_special_equipment(self):
        from config import Config
        return Config.CHEF_LEVELS.get(self.chef_level, {}).get('can_book_special', False)
    
    def get_equipment_priority(self):
        from config import Config
        return Config.CHEF_LEVELS.get(self.chef_level, {}).get('equipment_priority', 1)
