from datetime import datetime
from typing import List, Optional
from sqlalchemy.orm import Session
from models.inventory import Inventory, InventoryTransaction
from models.ingredient import Ingredient
from models.user import User
from config import Config

class InventoryService:
    def __init__(self, db: Session):
        self.db = db
        self._notification_service = None
        self._todo_service = None
    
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
    
    def get_inventory_by_ingredient(self, ingredient_id: int) -> Optional[Inventory]:
        """根据食材ID获取库存"""
        return self.db.query(Inventory).filter(
            Inventory.ingredient_id == ingredient_id
        ).first()
    
    def get_or_create_inventory(self, ingredient_id: int) -> Inventory:
        """获取或创建库存记录"""
        inventory = self.get_inventory_by_ingredient(ingredient_id)
        if not inventory:
            ingredient = self.db.query(Ingredient).filter(
                Ingredient.id == ingredient_id
            ).first()
            if not ingredient:
                raise ValueError(f"食材不存在: {ingredient_id}")
            
            inventory = Inventory(
                ingredient_id=ingredient_id,
                current_quantity=0.0,
                min_quantity=ingredient.min_stock
            )
            self.db.add(inventory)
            self.db.commit()
            self.db.refresh(inventory)
        
        return inventory
    
    def purchase_ingredient(self, ingredient_id: int, quantity: float, 
                            unit_price: float, operator_id: Optional[int] = None,
                            notes: str = '') -> Inventory:
        """
        采购食材（入库）
        """
        inventory = self.get_or_create_inventory(ingredient_id)
        previous_quantity = inventory.current_quantity
        
        # 创建库存交易记录
        transaction = InventoryTransaction(
            ingredient_id=ingredient_id,
            transaction_type='purchase',
            quantity=quantity,
            previous_quantity=previous_quantity,
            new_quantity=previous_quantity + quantity,
            unit_price=unit_price,
            total_cost=quantity * unit_price,
            reference_type='purchase',
            operator_id=operator_id,
            notes=notes
        )
        
        # 更新库存
        inventory.current_quantity += quantity
        inventory.last_purchase_date = datetime.utcnow()
        
        self.db.add(transaction)
        self.db.commit()
        self.db.refresh(inventory)
        
        return inventory
    
    def use_ingredient(self, ingredient_id: int, quantity: float,
                        reference_type: str = '', reference_id: Optional[int] = None,
                        operator_id: Optional[int] = None, notes: str = '') -> Inventory:
        """
        使用食材（出库）
        """
        inventory = self.get_inventory_by_ingredient(ingredient_id)
        if not inventory:
            raise ValueError(f"食材库存不存在: {ingredient_id}")
        
        if not inventory.can_fulfill_request(quantity):
            raise ValueError(
                f"库存不足。当前库存: {inventory.current_quantity}, "
                f"申请数量: {quantity}"
            )
        
        previous_quantity = inventory.current_quantity
        ingredient = self.db.query(Ingredient).filter(
            Ingredient.id == ingredient_id
        ).first()
        
        # 创建库存交易记录
        transaction = InventoryTransaction(
            ingredient_id=ingredient_id,
            transaction_type='usage',
            quantity=-quantity,
            previous_quantity=previous_quantity,
            new_quantity=previous_quantity - quantity,
            unit_price=ingredient.unit_price if ingredient else 0.0,
            total_cost=quantity * (ingredient.unit_price if ingredient else 0.0),
            reference_type=reference_type,
            reference_id=reference_id,
            operator_id=operator_id,
            notes=notes
        )
        
        # 更新库存
        inventory.current_quantity -= quantity
        
        self.db.add(transaction)
        self.db.commit()
        self.db.refresh(inventory)
        
        # 检查低库存并触发预警
        if inventory.is_low_stock():
            self._trigger_low_stock_alert(inventory)
        
        return inventory
    
    def waste_ingredient(self, ingredient_id: int, quantity: float,
                          reason: str = '', operator_id: Optional[int] = None) -> Inventory:
        """
        报废食材
        """
        inventory = self.get_inventory_by_ingredient(ingredient_id)
        if not inventory:
            raise ValueError(f"食材库存不存在: {ingredient_id}")
        
        if inventory.current_quantity < quantity:
            raise ValueError(
                f"库存不足。当前库存: {inventory.current_quantity}, "
                f"报废数量: {quantity}"
            )
        
        previous_quantity = inventory.current_quantity
        
        # 创建库存交易记录
        transaction = InventoryTransaction(
            ingredient_id=ingredient_id,
            transaction_type='waste',
            quantity=-quantity,
            previous_quantity=previous_quantity,
            new_quantity=previous_quantity - quantity,
            reference_type='waste',
            operator_id=operator_id,
            notes=reason
        )
        
        # 更新库存
        inventory.current_quantity -= quantity
        
        self.db.add(transaction)
        self.db.commit()
        self.db.refresh(inventory)
        
        return inventory
    
    def adjust_inventory(self, ingredient_id: int, new_quantity: float,
                          reason: str = '', operator_id: Optional[int] = None) -> Inventory:
        """
        调整库存（盘点）
        """
        inventory = self.get_or_create_inventory(ingredient_id)
        previous_quantity = inventory.current_quantity
        
        # 创建库存交易记录
        transaction = InventoryTransaction(
            ingredient_id=ingredient_id,
            transaction_type='adjustment',
            quantity=new_quantity - previous_quantity,
            previous_quantity=previous_quantity,
            new_quantity=new_quantity,
            reference_type='adjustment',
            operator_id=operator_id,
            notes=reason
        )
        
        # 更新库存
        inventory.current_quantity = new_quantity
        
        self.db.add(transaction)
        self.db.commit()
        self.db.refresh(inventory)
        
        return inventory
    
    def get_low_stock_items(self) -> List[Inventory]:
        """获取低库存物品"""
        return self.db.query(Inventory).filter(
            Inventory.current_quantity <= Inventory.min_quantity
        ).all()
    
    def check_ingredient_availability(self, ingredient_id: int, 
                                        required_quantity: float) -> tuple:
        """
        检查食材是否可用
        返回: (是否可用, 当前库存, 短缺数量)
        """
        inventory = self.get_inventory_by_ingredient(ingredient_id)
        if not inventory:
            return (False, 0.0, required_quantity)
        
        available = inventory.current_quantity >= required_quantity
        shortage = max(0.0, required_quantity - inventory.current_quantity)
        
        return (available, inventory.current_quantity, shortage)
    
    def get_transactions(self, ingredient_id: Optional[int] = None,
                          transaction_type: Optional[str] = None,
                          start_date: Optional[datetime] = None,
                          end_date: Optional[datetime] = None) -> List[InventoryTransaction]:
        """获取库存交易记录"""
        query = self.db.query(InventoryTransaction)
        
        if ingredient_id:
            query = query.filter(InventoryTransaction.ingredient_id == ingredient_id)
        if transaction_type:
            query = query.filter(InventoryTransaction.transaction_type == transaction_type)
        if start_date:
            query = query.filter(InventoryTransaction.created_at >= start_date)
        if end_date:
            query = query.filter(InventoryTransaction.created_at <= end_date)
        
        return query.order_by(InventoryTransaction.created_at.desc()).all()
    
    def _trigger_low_stock_alert(self, inventory: Inventory):
        """触发低库存预警"""
        from datetime import timedelta
        
        # 检查最近30分钟内是否已发送过预警
        recent_notifications = self.db.query('notifications').filter(
            'notifications.reference_type = :type AND '
            'notifications.reference_id = :ref_id AND '
            'notifications.created_at >= :time'
        ).params(
            type='ingredient',
            ref_id=inventory.ingredient_id,
            time=datetime.utcnow() - timedelta(minutes=Config.NOTIFICATION_LOW_STOCK_REPEAT_MINUTES)
        ).count() if hasattr(self.db, 'query') else 0
        
        # 简单检查方式（备用）
        if recent_notifications == 0:
            # 发送通知
            self.notification_service.send_low_stock_notification(inventory)
            
            # 创建待办事项（给行政总厨和主厨）
            senior_chefs = self.db.query(User).filter(
                User.chef_level.in_(['head', 'executive']),
                User.is_active == True
            ).all()
            
            ingredient = inventory.ingredient
            for chef in senior_chefs:
                self.todo_service.create_todo(
                    user_id=chef.id,
                    title=f"采购提醒：{ingredient.name} 库存不足",
                    description=f"食材【{ingredient.name}】库存不足。\n"
                               f"当前库存：{inventory.current_quantity} {ingredient.unit}\n"
                               f"最低库存：{inventory.min_quantity} {ingredient.unit}\n"
                               f"供应商：{ingredient.supplier or '未指定'}",
                    priority=3,
                    category='采购管理',
                    reference_type='ingredient',
                    reference_id=ingredient.id
                )
