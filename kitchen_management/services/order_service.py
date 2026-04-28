from datetime import datetime, timedelta
from typing import List, Optional
from sqlalchemy.orm import Session
from models.order import Order, OrderItem
from models.dish import Dish
from models.user import User
from config import Config

class OrderService:
    def __init__(self, db: Session):
        self.db = db
    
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
        
        return order
    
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
        
        return order_item
    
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
