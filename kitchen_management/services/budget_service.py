from datetime import datetime, date, timedelta
from typing import List, Optional, Dict
from sqlalchemy.orm import Session
from models.budget import Budget, BudgetTransaction
from models.dish import Dish, DishIngredient
from models.order import OrderItem
from models.ingredient import Ingredient
from config import Config

class BudgetService:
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
    
    def get_or_create_daily_budget(self, category: str, budget_date: date = None,
                                     daily_allocated: float = 0.0) -> Budget:
        """
        获取或创建每日预算
        如果预算不存在且提供了分配金额，则创建新预算
        """
        if budget_date is None:
            budget_date = date.today()
        
        budget = self.db.query(Budget).filter(
            Budget.category == category,
            Budget.budget_date == budget_date
        ).first()
        
        if not budget and daily_allocated > 0:
            budget = Budget(
                category=category,
                budget_date=budget_date,
                daily_allocated=daily_allocated,
                daily_frozen=0.0,
                daily_used=0.0
            )
            self.db.add(budget)
            self.db.commit()
            self.db.refresh(budget)
        
        return budget
    
    def allocate_daily_budget(self, category: str, amount: float,
                                budget_date: date = None,
                                operator_id: Optional[int] = None) -> Budget:
        """
        分配每日预算
        """
        if amount <= 0:
            raise ValueError("预算金额必须大于0")
        
        if budget_date is None:
            budget_date = date.today()
        
        budget = self.get_or_create_daily_budget(category, budget_date, amount)
        
        if budget.daily_allocated > 0:
            # 如果已有预算，更新分配金额
            previous_allocated = budget.daily_allocated
            budget.daily_allocated = amount
            
            # 创建交易记录
            transaction = BudgetTransaction(
                budget_id=budget.id,
                transaction_type='adjustment',
                amount=amount - previous_allocated,
                previous_frozen=budget.daily_frozen,
                previous_used=budget.daily_used,
                new_frozen=budget.daily_frozen,
                new_used=budget.daily_used,
                reference_type='budget_adjustment',
                operator_id=operator_id,
                notes=f'预算调整: {previous_allocated} -> {amount}'
            )
            self.db.add(transaction)
        else:
            # 新预算
            budget.daily_allocated = amount
            
            transaction = BudgetTransaction(
                budget_id=budget.id,
                transaction_type='allocate',
                amount=amount,
                previous_frozen=0.0,
                previous_used=0.0,
                new_frozen=0.0,
                new_used=0.0,
                reference_type='budget_allocation',
                operator_id=operator_id,
                notes=f'预算分配: {amount}'
            )
            self.db.add(transaction)
        
        self.db.commit()
        self.db.refresh(budget)
        
        return budget
    
    def calculate_dish_cost(self, dish: Dish, quantity: int = 1) -> float:
        """
        计算菜品的食材成本
        """
        total_cost = 0.0
        for dish_ingredient in dish.ingredients:
            if dish_ingredient.ingredient:
                total_cost += dish_ingredient.ingredient.unit_price * dish_ingredient.quantity
        
        return total_cost * quantity
    
    def freeze_budget_for_order_item(self, order_item: OrderItem,
                                        operator_id: Optional[int] = None) -> Budget:
        """
        为订单项冻结预算
        下单时自动冻结对应类别的食材采购额度
        """
        if not order_item.dish:
            raise ValueError(f"订单项 {order_item.id} 没有关联的菜品")
        
        dish = order_item.dish
        category = dish.category
        cost = self.calculate_dish_cost(dish, order_item.quantity)
        
        if cost <= 0:
            # 没有成本则不需要冻结
            return None
        
        # 获取或创建今日预算
        budget = self.get_or_create_daily_budget(category)
        if not budget:
            raise ValueError(f"类别 {category} 没有设置预算")
        
        # 检查预算是否足够
        if budget.is_over_budget(cost):
            raise ValueError(
                f"预算不足。类别: {category}, "
                f"可用预算: {budget.get_available_budget()}, "
                f"申请金额: {cost}"
            )
        
        # 记录冻结前的状态
        prev_frozen = budget.daily_frozen
        prev_used = budget.daily_used
        
        # 冻结预算
        budget.freeze_budget(cost)
        
        # 创建交易记录
        transaction = BudgetTransaction(
            budget_id=budget.id,
            transaction_type='freeze',
            amount=cost,
            previous_frozen=prev_frozen,
            previous_used=prev_used,
            new_frozen=budget.daily_frozen,
            new_used=budget.daily_used,
            reference_type='order_item',
            reference_id=order_item.id,
            operator_id=operator_id,
            notes=f"冻结订单菜品预算: {dish.name} x {order_item.quantity}"
        )
        
        self.db.add(transaction)
        self.db.commit()
        self.db.refresh(budget)
        
        # 检查预算预警
        self._check_budget_warning(budget)
        
        return budget
    
    def use_budget_for_material_issue(self, order_item: OrderItem,
                                        operator_id: Optional[int] = None) -> Budget:
        """
        领料时使用预算
        比对剩余库存与预算，超支禁止出库
        """
        if not order_item.dish:
            raise ValueError(f"订单项 {order_item.id} 没有关联的菜品")
        
        dish = order_item.dish
        category = dish.category
        cost = self.calculate_dish_cost(dish, order_item.quantity)
        
        if cost <= 0:
            return None
        
        # 获取今日预算
        budget = self.get_or_create_daily_budget(category)
        if not budget:
            raise ValueError(f"类别 {category} 没有设置预算")
        
        # 检查冻结预算是否足够
        if cost > budget.daily_frozen:
            raise ValueError(
                f"冻结预算不足。类别: {category}, "
                f"冻结金额: {budget.daily_frozen}, "
                f"使用金额: {cost}"
            )
        
        # 记录使用前的状态
        prev_frozen = budget.daily_frozen
        prev_used = budget.daily_used
        
        # 使用预算（从冻结转为使用）
        budget.use_budget(cost)
        
        # 创建交易记录
        transaction = BudgetTransaction(
            budget_id=budget.id,
            transaction_type='use',
            amount=cost,
            previous_frozen=prev_frozen,
            previous_used=prev_used,
            new_frozen=budget.daily_frozen,
            new_used=budget.daily_used,
            reference_type='order_item',
            reference_id=order_item.id,
            operator_id=operator_id,
            notes=f"使用订单菜品预算: {dish.name} x {order_item.quantity}"
        )
        
        self.db.add(transaction)
        self.db.commit()
        self.db.refresh(budget)
        
        return budget
    
    def unfreeze_budget(self, order_item: OrderItem,
                          operator_id: Optional[int] = None,
                          reason: str = '') -> Budget:
        """
        解冻预算（订单取消时）
        """
        if not order_item.dish:
            return None
        
        dish = order_item.dish
        category = dish.category
        cost = self.calculate_dish_cost(dish, order_item.quantity)
        
        if cost <= 0:
            return None
        
        budget = self.get_or_create_daily_budget(category)
        if not budget:
            return None
        
        # 记录解冻前的状态
        prev_frozen = budget.daily_frozen
        prev_used = budget.daily_used
        
        # 解冻预算
        budget.unfreeze_budget(cost)
        
        # 创建交易记录
        transaction = BudgetTransaction(
            budget_id=budget.id,
            transaction_type='unfreeze',
            amount=cost,
            previous_frozen=prev_frozen,
            previous_used=prev_used,
            new_frozen=budget.daily_frozen,
            new_used=budget.daily_used,
            reference_type='order_item',
            reference_id=order_item.id,
            operator_id=operator_id,
            notes=f"解冻订单菜品预算: {dish.name} x {order_item.quantity}. 原因: {reason}"
        )
        
        self.db.add(transaction)
        self.db.commit()
        self.db.refresh(budget)
        
        return budget
    
    def get_budget_status(self, category: str, budget_date: date = None) -> Dict:
        """
        获取预算状态
        """
        budget = self.get_or_create_daily_budget(category, budget_date)
        if not budget:
            return {
                'category': category,
                'date': budget_date or date.today(),
                'allocated': 0.0,
                'frozen': 0.0,
                'used': 0.0,
                'available': 0.0,
                'usage_percentage': 0.0,
                'is_warning': False
            }
        
        usage_percentage = budget.get_usage_percentage()
        is_warning = usage_percentage >= Config.BUDGET_WARNING_THRESHOLD * 100
        
        return {
            'category': category,
            'date': budget.budget_date,
            'allocated': budget.daily_allocated,
            'frozen': budget.daily_frozen,
            'used': budget.daily_used,
            'available': budget.get_available_budget(),
            'usage_percentage': usage_percentage,
            'is_warning': is_warning
        }
    
    def get_all_budgets(self, budget_date: date = None) -> List[Dict]:
        """
        获取所有类别的预算状态
        """
        if budget_date is None:
            budget_date = date.today()
        
        budgets = self.db.query(Budget).filter(
            Budget.budget_date == budget_date
        ).all()
        
        return [self.get_budget_status(b.category, budget_date) for b in budgets]
    
    def _check_budget_warning(self, budget: Budget):
        """
        检查预算预警
        """
        from models.user import User
        
        usage_percentage = budget.get_usage_percentage()
        if usage_percentage >= Config.BUDGET_WARNING_THRESHOLD * 100:
            # 发送通知
            self.notification_service.send_budget_warning_notification(budget)
            
            # 创建待办事项（给行政总厨）
            executive_chefs = self.db.query(User).filter(
                User.chef_level == 'executive',
                User.is_active == True
            ).all()
            
            for chef in executive_chefs:
                self.todo_service.create_todo(
                    user_id=chef.id,
                    title=f"预算预警：{budget.category} 类别",
                    description=f"【{budget.category}】类别今日预算使用已达预警线。\n"
                               f"日期：{budget.budget_date.strftime('%Y-%m-%d')}\n"
                               f"分配预算：¥{budget.daily_allocated:.2f}\n"
                               f"已使用：¥{budget.daily_used:.2f}\n"
                               f"已冻结：¥{budget.daily_frozen:.2f}\n"
                               f"可用预算：¥{budget.get_available_budget():.2f}\n"
                               f"使用比例：{usage_percentage:.1f}%",
                    priority=3,
                    category='预算管理',
                    reference_type='budget',
                    reference_id=budget.id
                )
    
    def get_budget_transactions(self, budget_id: int,
                                  start_date: Optional[datetime] = None,
                                  end_date: Optional[datetime] = None) -> List[BudgetTransaction]:
        """
        获取预算交易记录
        """
        query = self.db.query(BudgetTransaction).filter(
            BudgetTransaction.budget_id == budget_id
        )
        
        if start_date:
            query = query.filter(BudgetTransaction.created_at >= start_date)
        if end_date:
            query = query.filter(BudgetTransaction.created_at <= end_date)
        
        return query.order_by(BudgetTransaction.created_at.desc()).all()
