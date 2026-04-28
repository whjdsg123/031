from datetime import datetime, timedelta, date
from typing import List, Optional
from sqlalchemy.orm import Session
from models.order import Order, OrderItem
from models.dish import Dish
from models.user import User
from models.todo import Todo
from config import Config

class OrderService:
    def __init__(self, db: Session):
        self.db = db
        self._notification_service = None
        self._todo_service = None
        self._budget_service = None
    
    @property
    def notification_service(self):
        if self._notification_service is None:
            from services.notification_service import NotificationService
            self._notification_service = NotificationService(self.db)
        return self._notification_service
    
    @property
    def todo_service(self):
        if self._todo_service is None:
            from services.todo_service import TodoService
            self._todo_service = TodoService(self.db)
        return self._todo_service
    
    @property
    def budget_service(self):
        if self._budget_service is None:
            from services.budget_service import BudgetService
            self._budget_service = BudgetService(self.db)
        return self._budget_service
    
    def generate_order_number(self) -> str:
        """生成订单编号"""
        today = datetime.now().strftime('%Y%m%d')
        # 获取今天的订单数量
        count = self.db.query(Order).filter(
            Order.order_number.like(f'ORD{today}%')
        ).count() + 1
        return f'ORD{today}{count:04d}'
    
    def create_order(self, table_number: str, customer_name: str, 
                     dish_items: List[dict], notes: str = '', 
                     operator_id: Optional[int] = None) -> Order:
        """
        创建新订单
        dish_items: [{'dish_id': 1, 'quantity': 2, 'special_requests': ''}, ...]
        """
        order_number = self.generate_order_number()
        
        order = Order(
            order_number=order_number,
            table_number=table_number,
            customer_name=customer_name,
            status='pending',
            notes=notes
        )
        
        self.db.add(order)
        self.db.flush()
        
        total_amount = 0.0
        max_prep_time = 0
        
        for item in dish_items:
            dish = self.db.query(Dish).filter(Dish.id == item['dish_id']).first()
            if not dish or not dish.is_available:
                raise ValueError(f"菜品ID {item['dish_id']} 不存在或不可用")
            
            order_item = OrderItem(
                order_id=order.id,
                dish_id=dish.id,
                quantity=item.get('quantity', 1),
                price=dish.price,
                special_requests=item.get('special_requests', ''),
                status='pending'
            )
            
            self.db.add(order_item)
            total_amount += dish.price * order_item.quantity
            
            # 计算最长备餐时间
            dish_total_time = dish.prep_time + dish.cook_time
            if dish_total_time > max_prep_time:
                max_prep_time = dish_total_time
        
        order.total_amount = total_amount
        order.estimated_ready_time = datetime.utcnow() + timedelta(minutes=max_prep_time)
        
        self.db.commit()
        self.db.refresh(order)
        
        # 自动冻结预算
        self._freeze_budget_for_order(order)
        
        # 自动创建订单通知
        self._create_order_notifications(order)
        
        # 自动为订单项创建待办事项（分配给可用厨师）
        self._create_todos_for_order(order)
        
        return order
    
    def _freeze_budget_for_order(self, order: Order):
        """自动冻结订单预算"""
        for item in order.items:
            try:
                self.budget_service.freeze_budget_for_order_item(item)
            except ValueError as e:
                import logging
                logger = logging.getLogger(__name__)
                logger.warning(f"预算冻结失败: {e}")
    
    def _create_order_notifications(self, order: Order):
        """为新订单创建通知"""
        # 获取所有活跃的厨师
        active_chefs = self.db.query(User).filter(
            User.is_active == True
        ).all()
        
        for chef in active_chefs:
            self.notification_service.create_notification(
                user_id=chef.id,
                notification_type='new_order',
                title=f'新订单：{order.order_number}',
                message=f"桌号 {order.table_number} 有新订单。"
                       f"总金额：¥{order.total_amount:.2f}，"
                       f"预计出餐时间：{order.estimated_ready_time.strftime('%H:%M') if order.estimated_ready_time else '未设置'}。"
                       f"备注：{order.notes or '无'}",
                reference_type='order',
                reference_id=order.id,
                priority=2 if order.notes else 1
            )
    
    def _create_todos_for_order(self, order: Order):
        """为订单项创建待办事项"""
        # 获取所有可用厨师
        available_chefs = self.db.query(User).filter(
            User.is_active == True,
            User.chef_level.in_(['junior', 'senior', 'head'])
        ).all()
        
        if not available_chefs:
            return
        
        # 简单的轮询分配策略
        chef_index = 0
        num_chefs = len(available_chefs)
        
        for item in order.items:
            chef = available_chefs[chef_index % num_chefs]
            chef_index += 1
            
            try:
                self.todo_service.create_order_todo(item, chef.id)
            except Exception as e:
                import logging
                logger = logging.getLogger(__name__)
                logger.warning(f"创建待办事项失败: {e}")
    
    def get_order_by_number(self, order_number: str) -> Optional[Order]:
        """根据订单号获取订单"""
        return self.db.query(Order).filter(Order.order_number == order_number).first()
    
    def get_order_by_id(self, order_id: int) -> Optional[Order]:
        """根据ID获取订单"""
        return self.db.query(Order).filter(Order.id == order_id).first()
    
    def update_order_status(self, order_id: int, status: str, 
                            operator_id: Optional[int] = None) -> Order:
        """更新订单状态"""
        if status not in Config.ORDER_STATUS:
            raise ValueError(f"无效的订单状态: {status}")
        
        order = self.get_order_by_id(order_id)
        if not order:
            raise ValueError(f"订单不存在: {order_id}")
        
        order.status = status
        self.db.commit()
        self.db.refresh(order)
        
        return order
    
    def start_preparing(self, order_item_id: int, chef_id: int) -> OrderItem:
        """开始备菜"""
        order_item = self.db.query(OrderItem).filter(OrderItem.id == order_item_id).first()
        if not order_item:
            raise ValueError(f"订单项不存在: {order_item_id}")
        
        if order_item.status != 'pending':
            raise ValueError(f"订单项状态不允许开始备菜: {order_item.status}")
        
        order_item.status = 'preparing'
        order_item.assigned_chef_id = chef_id
        order_item.started_at = datetime.utcnow()
        
        # 检查订单状态
        self._update_order_status_if_needed(order_item.order_id)
        
        self.db.commit()
        self.db.refresh(order_item)
        
        # 自动更新待办事项状态
        self.todo_service.update_todo_status_by_reference(
            'order_item', order_item.id, chef_id, 'in_progress'
        )
        
        # 发送通知
        self._send_order_status_notification(order_item, '备菜中')
        
        return order_item
    
    def start_cooking(self, order_item_id: int) -> OrderItem:
        """开始烹饪"""
        order_item = self.db.query(OrderItem).filter(OrderItem.id == order_item_id).first()
        if not order_item:
            raise ValueError(f"订单项不存在: {order_item_id}")
        
        if order_item.status != 'preparing':
            raise ValueError(f"订单项状态不允许开始烹饪: {order_item.status}")
        
        order_item.status = 'cooking'
        
        # 检查订单状态
        self._update_order_status_if_needed(order_item.order_id)
        
        self.db.commit()
        self.db.refresh(order_item)
        
        # 发送通知
        self._send_order_status_notification(order_item, '烹饪中')
        
        return order_item
    
    def complete_dish(self, order_item_id: int) -> OrderItem:
        """完成菜品（出餐）"""
        order_item = self.db.query(OrderItem).filter(OrderItem.id == order_item_id).first()
        if not order_item:
            raise ValueError(f"订单项不存在: {order_item_id}")
        
        if order_item.status not in ['cooking', 'preparing']:
            raise ValueError(f"订单项状态不允许完成: {order_item.status}")
        
        order_item.status = 'ready'
        order_item.completed_at = datetime.utcnow()
        
        # 检查订单状态
        self._update_order_status_if_needed(order_item.order_id)
        
        self.db.commit()
        self.db.refresh(order_item)
        
        # 自动完成待办事项
        if order_item.assigned_chef_id:
            self.todo_service.update_todo_status_by_reference(
                'order_item', order_item.id, order_item.assigned_chef_id, 'completed'
            )
        
        # 发送通知
        self._send_order_status_notification(order_item, '已出餐')
        
        return order_item
    
    def _send_order_status_notification(self, order_item: OrderItem, status_text: str):
        """发送订单状态变更通知"""
        if not order_item.assigned_chef_id:
            return
        
        order = order_item.order
        dish = order_item.dish
        
        self.notification_service.create_notification(
            user_id=order_item.assigned_chef_id,
            notification_type='order_status',
            title=f"订单更新：{order.order_number} - {dish.name}",
            message=f"菜品【{dish.name}】状态已更新为【{status_text}】。"
                   f"订单：{order.order_number}，桌号：{order.table_number}。",
            reference_type='order_item',
            reference_id=order_item.id,
            priority=1
        )
    
    def deliver_order(self, order_id: int) -> Order:
        """订单送达"""
        order = self.get_order_by_id(order_id)
        if not order:
            raise ValueError(f"订单不存在: {order_id}")
        
        # 检查所有订单项是否都已出餐
        all_ready = all(item.status == 'ready' for item in order.items)
        if not all_ready:
            raise ValueError("还有菜品未完成，无法送达")
        
        # 更新所有订单项状态
        for item in order.items:
            item.status = 'delivered'
        
        order.status = 'delivered'
        self.db.commit()
        self.db.refresh(order)
        
        return order
    
    def cancel_order(self, order_id: int, reason: str = '') -> Order:
        """取消订单"""
        order = self.get_order_by_id(order_id)
        if not order:
            raise ValueError(f"订单不存在: {order_id}")
        
        if order.status in ['delivered', 'cancelled']:
            raise ValueError(f"订单状态不允许取消: {order.status}")
        
        order.status = 'cancelled'
        if reason:
            order.notes = (order.notes or '') + f'\n取消原因: {reason}'
        
        # 更新订单项状态
        for item in order.items:
            item.status = 'cancelled'
        
        self.db.commit()
        self.db.refresh(order)
        
        return order
    
    def _update_order_status_if_needed(self, order_id: int):
        """根据订单项状态更新订单状态"""
        order = self.get_order_by_id(order_id)
        if not order:
            return
        
        statuses = [item.status for item in order.items]
        
        if all(s == 'cancelled' for s in statuses):
            order.status = 'cancelled'
        elif all(s == 'delivered' for s in statuses):
            order.status = 'delivered'
        elif all(s == 'ready' for s in statuses):
            order.status = 'ready'
        elif any(s == 'cooking' for s in statuses):
            order.status = 'cooking'
        elif any(s == 'preparing' for s in statuses):
            order.status = 'preparing'
        elif any(s == 'pending' for s in statuses):
            order.status = 'pending'
        
        self.db.commit()
    
    def get_pending_orders(self) -> List[Order]:
        """获取待处理订单"""
        return self.db.query(Order).filter(
            Order.status.in_(['pending', 'preparing', 'cooking'])
        ).order_by(Order.created_at).all()
    
    def get_orders_by_status(self, status: str) -> List[Order]:
        """根据状态获取订单"""
        return self.db.query(Order).filter(
            Order.status == status
        ).order_by(Order.created_at).all()
    
    def get_orders_by_date(self, start_date: datetime, end_date: datetime) -> List[Order]:
        """获取指定日期范围内的订单"""
        return self.db.query(Order).filter(
            Order.created_at >= start_date,
            Order.created_at <= end_date
        ).order_by(Order.created_at).all()
