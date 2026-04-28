from datetime import datetime, date, timedelta
from typing import List, Optional, Dict
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
from models.todo import Todo, TodoAssignment
from models.user import User
from models.order import Order, OrderItem
from models.new_dish import NewDishProposal
from models.budget import Budget
from config import Config


class TodoService:
    def __init__(self, db: Session):
        self.db = db
    
    def create_todo(self, user_id: int, title: str, description: str = '',
                    priority: int = 1, category: str = '',
                    reference_type: str = '', reference_id: int = None,
                    due_time: datetime = None, todo_date: date = None) -> Todo:
        """
        创建待办事项
        """
        if todo_date is None:
            todo_date = date.today()
        
        todo = Todo(
            user_id=user_id,
            title=title,
            description=description,
            priority=priority,
            category=category,
            status='pending',
            reference_type=reference_type,
            reference_id=reference_id,
            due_time=due_time,
            todo_date=todo_date
        )
        
        self.db.add(todo)
        self.db.commit()
        self.db.refresh(todo)
        
        return todo
    
    def get_todo_by_id(self, todo_id: int) -> Optional[Todo]:
        """根据ID获取待办事项"""
        return self.db.query(Todo).filter(Todo.id == todo_id).first()
    
    def get_user_todos(self, user_id: int, status: str = None,
                        todo_date: date = None, category: str = None,
                        priority: int = None, limit: int = 100) -> List[Todo]:
        """
        获取用户的待办事项
        """
        query = self.db.query(Todo).filter(Todo.user_id == user_id)
        
        if status:
            query = query.filter(Todo.status == status)
        if todo_date:
            query = query.filter(Todo.todo_date == todo_date)
        if category:
            query = query.filter(Todo.category == category)
        if priority:
            query = query.filter(Todo.priority == priority)
        
        return query.order_by(
            Todo.priority.desc(),
            Todo.due_time.asc().nulls_last(),
            Todo.created_at.desc()
        ).limit(limit).all()
    
    def get_pending_todos(self, user_id: int, todo_date: date = None) -> List[Todo]:
        """获取待处理的待办事项"""
        return self.get_user_todos(
            user_id=user_id,
            status='pending',
            todo_date=todo_date
        )
    
    def get_in_progress_todos(self, user_id: int, todo_date: date = None) -> List[Todo]:
        """获取进行中的待办事项"""
        return self.get_user_todos(
            user_id=user_id,
            status='in_progress',
            todo_date=todo_date
        )
    
    def get_overdue_todos(self, user_id: int) -> List[Todo]:
        """获取逾期的待办事项"""
        now = datetime.utcnow()
        return self.db.query(Todo).filter(
            Todo.user_id == user_id,
            Todo.status.in_(['pending', 'in_progress']),
            Todo.due_time < now
        ).order_by(Todo.due_time.asc()).all()
    
    def update_todo_status(self, todo_id: int, status: str,
                            user_id: int, notes: str = '') -> Todo:
        """
        更新待办事项状态
        """
        todo = self.get_todo_by_id(todo_id)
        if not todo:
            raise ValueError(f"待办事项不存在: {todo_id}")
        
        # 检查权限
        if todo.user_id != user_id:
            # 检查用户是否是更高权限级别
            user = self.db.query(User).filter(User.id == user_id).first()
            todo_owner = self.db.query(User).filter(User.id == todo.user_id).first()
            
            if not user or not todo_owner:
                raise ValueError("用户不存在")
            
            if not user.has_chef_priority('head') or user.chef_level == todo_owner.chef_level:
                raise ValueError("您没有权限修改此待办事项")
        
        if status == 'in_progress':
            todo.mark_as_in_progress(user_id)
        elif status == 'completed':
            todo.mark_as_completed(user_id, notes)
        elif status == 'cancelled':
            todo.mark_as_cancelled(user_id, notes)
        else:
            raise ValueError(f"无效的状态: {status}")
        
        self.db.commit()
        self.db.refresh(todo)
        
        return todo
    
    def assign_todo(self, todo_id: int, assigned_to: int,
                    assigned_by: int, notes: str = '') -> TodoAssignment:
        """
        分配待办事项
        """
        todo = self.get_todo_by_id(todo_id)
        if not todo:
            raise ValueError(f"待办事项不存在: {todo_id}")
        
        # 检查分配者权限
        assigner = self.db.query(User).filter(User.id == assigned_by).first()
        assignee = self.db.query(User).filter(User.id == assigned_to).first()
        
        if not assigner or not assignee:
            raise ValueError("用户不存在")
        
        # 分配者必须是更高权限级别或同一级别的管理者
        if not assigner.has_chef_priority('senior'):
            raise ValueError("您没有权限分配待办事项")
        
        assignment = TodoAssignment(
            todo_id=todo_id,
            assigned_to=assigned_to,
            assigned_by=assigned_by,
            notes=notes
        )
        
        # 更新待办事项的用户
        todo.user_id = assigned_to
        
        self.db.add(assignment)
        self.db.commit()
        self.db.refresh(assignment)
        
        return assignment
    
    def create_order_todo(self, order_item: OrderItem, chef_id: int) -> Todo:
        """
        为订单项创建待办事项
        """
        order = order_item.order
        dish = order_item.dish
        
        due_time = None
        if order.estimated_ready_time:
            due_time = order.estimated_ready_time
        
        todo = self.create_todo(
            user_id=chef_id,
            title=f"制作: {dish.name} (订单 {order.order_number})",
            description=f"桌号: {order.table_number}, 数量: {order_item.quantity}份\n"
                       f"特殊要求: {order_item.special_requests or '无'}",
            priority=2 if order_item.special_requests else 1,
            category='订单制作',
            reference_type='order_item',
            reference_id=order_item.id,
            due_time=due_time
        )
        
        return todo
    
    def create_new_dish_review_todo(self, proposal: NewDishProposal) -> List[Todo]:
        """
        为新菜提案创建审核待办事项
        """
        # 获取所有行政总厨
        executive_chefs = self.db.query(User).filter(
            User.chef_level == 'executive',
            User.is_active == True
        ).all()
        
        todos = []
        for chef in executive_chefs:
            todo = self.create_todo(
                user_id=chef.id,
                title=f"审核新菜提案: {proposal.name}",
                description=f"提案编号: {proposal.proposal_number}\n"
                           f"提交人: {proposal.submitter.full_name}\n"
                           f"建议价格: ¥{proposal.suggested_price:.2f}\n"
                           f"查重相似度: {proposal.similarity_score:.0%}",
                priority=2,
                category='新菜审核',
                reference_type='new_dish',
                reference_id=proposal.id,
                due_time=datetime.utcnow() + timedelta(hours=24)
            )
            todos.append(todo)
        
        return todos
    
    def create_budget_review_todo(self, budget: Budget) -> List[Todo]:
        """
        为预算预警创建待办事项
        """
        # 获取所有行政总厨
        executive_chefs = self.db.query(User).filter(
            User.chef_level == 'executive',
            User.is_active == True
        ).all()
        
        todos = []
        usage_percentage = budget.get_usage_percentage()
        
        for chef in executive_chefs:
            todo = self.create_todo(
                user_id=chef.id,
                title=f"预算预警: {budget.category}",
                description=f"日期: {budget.budget_date}\n"
                           f"分配预算: ¥{budget.daily_allocated:.2f}\n"
                           f"已使用: ¥{budget.daily_used:.2f}\n"
                           f"使用比例: {usage_percentage:.1f}%",
                priority=3,  # 高优先级
                category='预算管理',
                reference_type='budget',
                reference_id=budget.id,
                due_time=datetime.utcnow() + timedelta(hours=2)
            )
            todos.append(todo)
        
        return todos
    
    def get_todo_statistics(self, user_id: int, todo_date: date = None) -> Dict:
        """
        获取待办事项统计
        """
        if todo_date is None:
            todo_date = date.today()
        
        todos = self.db.query(Todo).filter(
            Todo.user_id == user_id,
            Todo.todo_date == todo_date
        ).all()
        
        total = len(todos)
        pending = sum(1 for t in todos if t.status == 'pending')
        in_progress = sum(1 for t in todos if t.status == 'in_progress')
        completed = sum(1 for t in todos if t.status == 'completed')
        cancelled = sum(1 for t in todos if t.status == 'cancelled')
        overdue = sum(1 for t in todos if t.is_overdue())
        
        high_priority = sum(1 for t in todos if t.priority == 3)
        medium_priority = sum(1 for t in todos if t.priority == 2)
        low_priority = sum(1 for t in todos if t.priority == 1)
        
        completion_rate = (completed / total * 100) if total > 0 else 0
        
        return {
            'date': todo_date,
            'total': total,
            'pending': pending,
            'in_progress': in_progress,
            'completed': completed,
            'cancelled': cancelled,
            'overdue': overdue,
            'high_priority': high_priority,
            'medium_priority': medium_priority,
            'low_priority': low_priority,
            'completion_rate': completion_rate
        }
    
    def mark_todo_complete_by_reference(self, reference_type: str, reference_id: int,
                                          user_id: int) -> bool:
        """
        根据关联标记待办事项完成
        """
        todos = self.db.query(Todo).filter(
            Todo.reference_type == reference_type,
            Todo.reference_id == reference_id,
            Todo.status.in_(['pending', 'in_progress'])
        ).all()
        
        for todo in todos:
            todo.mark_as_completed(user_id)
        
        self.db.commit()
        return len(todos) > 0
    
    def update_todo_status_by_reference(self, reference_type: str, reference_id: int,
                                         user_id: int, status: str, notes: str = '') -> bool:
        """
        根据关联更新待办事项状态
        """
        todos = self.db.query(Todo).filter(
            Todo.reference_type == reference_type,
            Todo.reference_id == reference_id,
            Todo.status.in_(['pending', 'in_progress'])
        ).all()
        
        for todo in todos:
            try:
                self.update_todo_status(todo.id, status, user_id, notes)
            except ValueError:
                # 忽略权限错误
                pass
        
        return len(todos) > 0
