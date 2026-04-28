from datetime import datetime, date
from sqlalchemy import Column, Integer, String, DateTime, Date, ForeignKey, Text, Boolean
from sqlalchemy.orm import relationship
from database import Base

class Todo(Base):
    __tablename__ = 'todos'
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(Text, default='')
    priority = Column(Integer, default=1)  # 1: 低, 2: 中, 3: 高
    category = Column(String(50), default='')  # 待办分类
    status = Column(String(20), default='pending')  # pending, in_progress, completed, cancelled
    reference_type = Column(String(50), default='')  # 关联类型
    reference_id = Column(Integer, nullable=True)  # 关联ID
    due_time = Column(DateTime, nullable=True)  # 截止时间
    todo_date = Column(Date, nullable=False, index=True)  # 待办日期
    completed_at = Column(DateTime, nullable=True)
    completed_by = Column(Integer, ForeignKey('users.id'), nullable=True)
    notes = Column(Text, default='')
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    user = relationship("User", foreign_keys=[user_id])
    completer = relationship("User", foreign_keys=[completed_by])
    
    def __repr__(self):
        return f"<Todo {self.title} ({self.status})>"
    
    def mark_as_in_progress(self, user_id: int):
        """标记为进行中"""
        self.status = 'in_progress'
        return True
    
    def mark_as_completed(self, user_id: int, notes: str = ''):
        """标记为已完成"""
        self.status = 'completed'
        self.completed_at = datetime.utcnow()
        self.completed_by = user_id
        if notes:
            self.notes = (self.notes or '') + f'\n完成备注: {notes}'
        return True
    
    def mark_as_cancelled(self, user_id: int, reason: str = ''):
        """标记为已取消"""
        self.status = 'cancelled'
        if reason:
            self.notes = (self.notes or '') + f'\n取消原因: {reason}'
        return True
    
    def is_overdue(self):
        """检查是否逾期"""
        if not self.due_time:
            return False
        return self.status in ['pending', 'in_progress'] and datetime.utcnow() > self.due_time
    
    def get_priority_name(self):
        """获取优先级名称"""
        priority_names = {1: '低', 2: '中', 3: '高'}
        return priority_names.get(self.priority, '未知')
    
    def get_status_name(self):
        """获取状态名称"""
        status_names = {
            'pending': '待处理',
            'in_progress': '进行中',
            'completed': '已完成',
            'cancelled': '已取消'
        }
        return status_names.get(self.status, self.status)


class TodoAssignment(Base):
    __tablename__ = 'todo_assignments'
    
    id = Column(Integer, primary_key=True, index=True)
    todo_id = Column(Integer, ForeignKey('todos.id'), nullable=False)
    assigned_to = Column(Integer, ForeignKey('users.id'), nullable=False)
    assigned_by = Column(Integer, ForeignKey('users.id'), nullable=False)
    notes = Column(Text, default='')
    created_at = Column(DateTime, default=datetime.utcnow)
    
    todo = relationship("Todo")
    assignee = relationship("User", foreign_keys=[assigned_to])
    assigner = relationship("User", foreign_keys=[assigned_by])
    
    def __repr__(self):
        return f"<TodoAssignment TodoID={self.todo_id}, AssignedTo={self.assigned_to}>"
