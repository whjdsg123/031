#!/usr/bin/env python3
"""
餐厅后厨管理系统 - 增强版演示
展示自动调度、自动预警、强制查重、待办事项、自动提醒等功能
"""

import sys
import time
import logging
from datetime import datetime, timedelta, date
from sqlalchemy.orm import Session

from database import init_db, SessionLocal
from config import Config

# 导入模型
from models.user import User
from models.ingredient import Ingredient
from models.dish import Dish, DishIngredient
from models.order import Order, OrderItem
from models.inventory import Inventory, InventoryTransaction
from models.budget import Budget, BudgetTransaction
from models.new_dish import NewDishProposal, NewDishIngredient
from models.equipment import Equipment, EquipmentBooking, EquipmentUsage
from models.notification import Notification, Message
from models.todo import Todo, TodoAssignment

# 导入服务
from services.order_service import OrderService
from services.inventory_service import InventoryService
from services.budget_service import BudgetService
from services.new_dish_service import NewDishService
from services.equipment_service import EquipmentService
from services.notification_service import NotificationService
from services.todo_service import TodoService

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def print_header(title):
    """打印标题"""
    print("\n" + "=" * 60)
    print(f"  {title}")
    print("=" * 60)


def print_subheader(title):
    """打印子标题"""
    print(f"\n  [{title}]")
    print("  " + "-" * 50)


def create_enhanced_sample_data(db: Session):
    """创建增强版示例数据"""
    print_header("创建示例数据")
    
    # 1. 创建用户（厨师）
    print_subheader("创建用户")
    users = [
        {
            'username': 'admin',
            'password_hash': 'hashed_password_1',
            'email': 'admin@restaurant.com',
            'full_name': '张总厨',
            'chef_level': 'executive'
        },
        {
            'username': 'head_chef',
            'password_hash': 'hashed_password_2',
            'email': 'head@restaurant.com',
            'full_name': '李主厨',
            'chef_level': 'head'
        },
        {
            'username': 'senior_chef1',
            'password_hash': 'hashed_password_3',
            'email': 'senior1@restaurant.com',
            'full_name': '王师傅',
            'chef_level': 'senior'
        },
        {
            'username': 'junior_chef1',
            'password_hash': 'hashed_password_4',
            'email': 'junior1@restaurant.com',
            'full_name': '小赵',
            'chef_level': 'junior'
        }
    ]
    
    created_users = {}
    for user_data in users:
        user = User(**user_data)
        db.add(user)
        db.flush()
        created_users[user.username] = user
        print(f"    ✓ 创建用户: {user.full_name} ({user.chef_level})")
    
    # 2. 创建食材
    print_subheader("创建食材")
    ingredients = [
        {'name': '新鲜牛肉', 'category': '肉类', 'unit': 'kg', 'unit_price': 88.0, 'min_stock': 10.0, 'supplier': '优质肉类供应商'},
        {'name': '鸡胸肉', 'category': '肉类', 'unit': 'kg', 'unit_price': 35.0, 'min_stock': 15.0, 'supplier': '禽肉供应商'},
        {'name': '新鲜鲈鱼', 'category': '海鲜', 'unit': 'kg', 'unit_price': 65.0, 'min_stock': 5.0, 'supplier': '海鲜水产公司'},
        {'name': '西兰花', 'category': '蔬菜', 'unit': 'kg', 'unit_price': 8.5, 'min_stock': 20.0, 'supplier': '本地蔬菜基地'},
        {'name': '胡萝卜', 'category': '蔬菜', 'unit': 'kg', 'unit_price': 4.5, 'min_stock': 25.0, 'supplier': '本地蔬菜基地'},
        {'name': '土豆', 'category': '蔬菜', 'unit': 'kg', 'unit_price': 3.0, 'min_stock': 30.0, 'supplier': '土豆供应商'},
        {'name': '生抽', 'category': '调料', 'unit': '升', 'unit_price': 15.0, 'min_stock': 10.0, 'supplier': '调料供应商'},
        {'name': '老抽', 'category': '调料', 'unit': '升', 'unit_price': 18.0, 'min_stock': 8.0, 'supplier': '调料供应商'},
        {'name': '料酒', 'category': '调料', 'unit': '升', 'unit_price': 12.0, 'min_stock': 10.0, 'supplier': '调料供应商'},
        {'name': '食用油', 'category': '调料', 'unit': '升', 'unit_price': 25.0, 'min_stock': 15.0, 'supplier': '粮油供应商'}
    ]
    
    created_ingredients = {}
    for ing_data in ingredients:
        ingredient = Ingredient(**ing_data)
        db.add(ingredient)
        db.flush()
        created_ingredients[ingredient.name] = ingredient
        
        # 创建初始库存（最低库存的2倍）
        inventory = Inventory(
            ingredient_id=ingredient.id,
            current_quantity=ingredient.min_stock * 2,
            min_quantity=ingredient.min_stock
        )
        db.add(inventory)
        print(f"    ✓ 创建食材: {ingredient.name}, 初始库存: {inventory.current_quantity} {ingredient.unit}")
    
    # 3. 创建菜品和配方
    print_subheader("创建菜品和配方")
    dishes_data = [
        {
            'name': '红烧牛肉',
            'category': '热菜',
            'price': 88.0,
            'prep_time': 15,
            'cook_time': 60,
            'description': '精选优质牛肉，慢火炖煮，入口即化',
            'ingredients': [
                ('新鲜牛肉', 0.5, '切块'),
                ('土豆', 0.3, '切块'),
                ('生抽', 0.03, '调味'),
                ('老抽', 0.02, '上色'),
                ('料酒', 0.02, '去腥')
            ]
        },
        {
            'name': '清蒸鲈鱼',
            'category': '热菜',
            'price': 128.0,
            'prep_time': 10,
            'cook_time': 15,
            'description': '新鲜鲈鱼，清蒸保留原味，鲜嫩可口',
            'ingredients': [
                ('新鲜鲈鱼', 0.8, '处理干净'),
                ('生抽', 0.02, '淋汁'),
                ('食用油', 0.03, '淋油')
            ]
        },
        {
            'name': '宫保鸡丁',
            'category': '热菜',
            'price': 48.0,
            'prep_time': 10,
            'cook_time': 10,
            'description': '经典川菜，鸡肉嫩滑，花生酥脆',
            'ingredients': [
                ('鸡胸肉', 0.3, '切丁'),
                ('胡萝卜', 0.1, '切丁'),
                ('生抽', 0.02, '调味'),
                ('食用油', 0.05, '烹饪')
            ]
        }
    ]
    
    created_dishes = {}
    for dish_data in dishes_data:
        ingredients = dish_data.pop('ingredients')
        dish = Dish(**dish_data)
        db.add(dish)
        db.flush()
        created_dishes[dish.name] = dish
        
        # 添加菜品配料
        for ing_name, quantity, notes in ingredients:
            ingredient = created_ingredients.get(ing_name)
            if ingredient:
                dish_ingredient = DishIngredient(
                    dish_id=dish.id,
                    ingredient_id=ingredient.id,
                    quantity=quantity,
                    notes=notes
                )
                db.add(dish_ingredient)
        
        print(f"    ✓ 创建菜品: {dish.name} (¥{dish.price:.2f})")
    
    # 4. 创建今日预算
    print_subheader("创建预算")
    budget_categories = ['热菜', '凉菜', '汤', '主食']
    for category in budget_categories:
        budget = Budget(
            category=category,
            budget_date=date.today(),
            daily_allocated=5000.0 if category == '热菜' else 2000.0,
            daily_frozen=0.0,
            daily_used=0.0
        )
        db.add(budget)
        print(f"    ✓ 创建预算: {category}, 分配 ¥{budget.daily_allocated:.2f}")
    
    # 5. 创建设备（灶台和烤箱）
    print_subheader("创建设备")
    equipments = [
        {'name': '主灶台1号', 'equipment_type': 'stove', 'code': 'STOVE-001', 'location': '主厨房A区', 'is_special': False, 'min_chef_level': 'junior', 'energy_consumption_rate': 0.5},
        {'name': '主灶台2号', 'equipment_type': 'stove', 'code': 'STOVE-002', 'location': '主厨房A区', 'is_special': False, 'min_chef_level': 'junior', 'energy_consumption_rate': 0.5},
        {'name': '专用炒灶', 'equipment_type': 'stove', 'code': 'STOVE-SPECIAL', 'location': 'VIP厨房', 'is_special': True, 'min_chef_level': 'head', 'energy_consumption_rate': 0.8},
        {'name': '大型烤箱1号', 'equipment_type': 'oven', 'code': 'OVEN-001', 'location': '主厨房B区', 'is_special': False, 'min_chef_level': 'senior', 'energy_consumption_rate': 1.2}
    ]
    
    for eq_data in equipments:
        equipment = Equipment(**eq_data)
        db.add(equipment)
        print(f"    ✓ 创建设备: {equipment.name} ({equipment.get_type_name()})")
    
    db.commit()
    print("\n✓ 示例数据创建完成！")
    
    return {
        'users': created_users,
        'ingredients': created_ingredients,
        'dishes': created_dishes
    }


def demonstrate_auto_notifications(db: Session, sample_data: dict):
    """演示自动通知和待办事项"""
    print_header("自动通知与待办事项演示")
    
    order_service = OrderService(db)
    notification_service = NotificationService(db)
    todo_service = TodoService(db)
    
    users = sample_data['users']
    dishes = sample_data['dishes']
    
    print_subheader("创建订单（自动触发通知和待办）")
    
    # 创建订单
    dish_items = [
        {'dish_id': dishes['红烧牛肉'].id, 'quantity': 1, 'special_requests': '少辣'},
        {'dish_id': dishes['宫保鸡丁'].id, 'quantity': 2, 'special_requests': ''}
    ]
    
    order = order_service.create_order(
        table_number='B05',
        customer_name='李先生',
        dish_items=dish_items,
        notes=''
    )
    
    print(f"  ✓ 创建订单: {order.order_number}")
    print(f"    桌号: {order.table_number}")
    print(f"    总金额: ¥{order.total_amount:.2f}")
    
    # 检查自动创建的通知
    print_subheader("检查自动创建的通知")
    for user in users.values():
        unread_count = notification_service.get_unread_count(user.id)
        if unread_count > 0:
            print(f"  {user.full_name}: {unread_count} 条未读通知")
            
            # 显示最近的通知
            notifications = notification_service.get_user_notifications(
                user.id, is_read=False, limit=3
            )
            for notif in notifications:
                print(f"    - [{notif.get_priority_name()}] {notif.title}")
    
    # 检查自动创建的待办事项
    print_subheader("检查自动创建的待办事项")
    for user in users.values():
        pending_todos = todo_service.get_pending_todos(user.id)
        if pending_todos:
            print(f"  {user.full_name}: {len(pending_todos)} 个待办事项")
            for todo in pending_todos[:3]:
                print(f"    - [{todo.get_priority_name()}] {todo.title}")
    
    # 厨师认领订单
    print_subheader("厨师认领订单（更新待办状态）")
    senior_chef = users['senior_chef1']
    
    for item in order.items:
        try:
            updated_item = order_service.start_preparing(item.id, senior_chef.id)
            print(f"  ✓ {senior_chef.full_name} 认领: {item.dish.name}")
            print(f"    状态: {updated_item.get_status_name()}")
        except ValueError as e:
            print(f"  ✗ 认领失败: {e}")
    
    # 检查待办状态更新
    print_subheader("检查待办事项状态更新")
    in_progress_todos = todo_service.get_in_progress_todos(senior_chef.id)
    for todo in in_progress_todos:
        print(f"  - {todo.title} 状态: {todo.get_status_name()}")
    
    db.commit()
    return order


def demonstrate_duplicate_check(db: Session, sample_data: dict):
    """演示强制查重功能"""
    print_header("强制查重功能演示")
    
    new_dish_service = NewDishService(db)
    users = sample_data['users']
    ingredients = sample_data['ingredients']
    
    junior_chef = users['junior_chef1']
    beef_ing = ingredients['新鲜牛肉']
    potato_ing = ingredients['土豆']
    
    print_subheader("尝试创建与现有菜品高度相似的新菜")
    
    # 创建一个与"红烧牛肉"高度相似的提案
    print("  创建提案: 土豆炖牛肉（与红烧牛肉高度相似）")
    try:
        proposal = new_dish_service.create_proposal(
            name='土豆炖牛肉',
            category='热菜',
            suggested_price=95.0,
            prep_time=15,
            cook_time=55,
            description='土豆炖牛肉，香浓可口',
            cooking_method='慢火炖煮',
            presentation='普通装盘',
            submitter_id=junior_chef.id,
            ingredients=[
                {'ingredient_id': beef_ing.id, 'quantity': 0.5, 'notes': '切块'},
                {'ingredient_id': potato_ing.id, 'quantity': 0.3, 'notes': '切块'}
            ]
        )
        print(f"  ✓ 提案创建成功: {proposal.proposal_number}")
    except ValueError as e:
        print(f"  ✗ 创建失败: {e}")
        return
    
    # 尝试提交（应该会因为查重而阻止）
    print_subheader("尝试提交提案（强制查重）")
    print(f"  配置: 阻止阈值 {Config.DISH_DUPLICATE_BLOCK_THRESHOLD*100:.0f}%")
    print(f"        警告阈值 {Config.DISH_DUPLICATE_WARNING_THRESHOLD*100:.0f}%")
    
    try:
        submitted = new_dish_service.submit_proposal(proposal.id)
        print(f"  ✓ 提交成功，相似度: {submitted.similarity_score:.0%}")
        print(f"  查重结果: {submitted.duplicate_check_result}")
    except ValueError as e:
        print(f"  ✗ 提交被阻止: {e}")
        
        # 演示行政总厨强制提交
        print_subheader("行政总厨强制提交")
        exec_chef = users['admin']
        try:
            submitted = new_dish_service.submit_proposal(
                proposal.id, 
                force_submit=True,
                operator_id=exec_chef.id
            )
            print(f"  ✓ 行政总厨强制提交成功")
            print(f"    相似度: {submitted.similarity_score:.0%}")
        except ValueError as e:
            print(f"  ✗ 强制提交失败: {e}")
    
    db.commit()


def demonstrate_budget_control(db: Session, sample_data: dict):
    """演示预算管控与自动预警"""
    print_header("预算管控与自动预警演示")
    
    order_service = OrderService(db)
    budget_service = BudgetService(db)
    todo_service = TodoService(db)
    
    users = sample_data['users']
    dishes = sample_data['dishes']
    
    exec_chef = users['admin']
    
    print_subheader("当前预算状态")
    budget_status = budget_service.get_budget_status('热菜')
    print(f"  类别: {budget_status['category']}")
    print(f"  分配: ¥{budget_status['allocated']:.2f}")
    print(f"  已用: ¥{budget_status['used']:.2f}")
    print(f"  冻结: ¥{budget_status['frozen']:.2f}")
    print(f"  可用: ¥{budget_status['available']:.2f}")
    print(f"  使用比例: {budget_status['usage_percentage']:.1f}%")
    
    # 创建大量订单来触发预算预警
    print_subheader("创建大量订单触发预算预警")
    print("  预警阈值: 90%")
    
    # 模拟大量使用预算
    # 先获取预算
    budget = budget_service.get_or_create_daily_budget('热菜')
    
    # 手动设置已使用量来演示预警
    # (实际使用中这会通过订单自动触发)
    original_used = budget.daily_used
    budget.daily_used = budget.daily_allocated * 0.92  # 92%
    
    print(f"  模拟使用: ¥{budget.daily_used:.2f} (92% of ¥{budget.daily_allocated:.2f})")
    
    # 手动触发预算预警检查
    db.commit()
    db.refresh(budget)
    
    # 检查是否创建了预警待办
    print_subheader("检查自动创建的预警待办")
    warning_todos = todo_service.get_pending_todos(exec_chef.id)
    budget_todos = [t for t in warning_todos if t.category == '预算管理']
    
    if budget_todos:
        print(f"  ✓ 发现 {len(budget_todos)} 个预算预警待办")
        for todo in budget_todos:
            print(f"    - [{todo.get_priority_name()}] {todo.title}")
    else:
        print("  - 无预算预警待办（可能需要实际使用触发）")
    
    # 恢复原始值
    budget.daily_used = original_used
    db.commit()
    
    print_subheader("预算超支演示")
    print("  尝试使用超出预算的金额...")
    
    # 创建一个订单，其食材成本超过可用预算
    # 这会在 freeze_budget_for_order_item 时失败
    dish_items = [
        {'dish_id': dishes['红烧牛肉'].id, 'quantity': 50, 'special_requests': ''}
    ]
    
    try:
        order = order_service.create_order(
            table_number='TEST',
            customer_name='测试',
            dish_items=dish_items,
            notes=''
        )
        print(f"  ✓ 订单创建成功: {order.order_number}")
    except ValueError as e:
        print(f"  ✗ 预算不足: {e}")


def demonstrate_inventory_alert(db: Session, sample_data: dict):
    """演示库存预警"""
    print_header("库存预警演示")
    
    inventory_service = InventoryService(db)
    todo_service = TodoService(db)
    
    users = sample_data['users']
    ingredients = sample_data['ingredients']
    
    exec_chef = users['admin']
    head_chef = users['head_chef']
    
    print_subheader("当前库存状态")
    beef_ing = ingredients['新鲜牛肉']
    inventory = inventory_service.get_inventory_by_ingredient(beef_ing.id)
    
    print(f"  食材: {beef_ing.name}")
    print(f"  当前库存: {inventory.current_quantity} {beef_ing.unit}")
    print(f"  最低库存: {inventory.min_quantity} {beef_ing.unit}")
    print(f"  是否低库存: {'是' if inventory.is_low_stock() else '否'}")
    
    # 模拟使用库存到低于阈值
    print_subheader("模拟使用库存触发预警")
    
    # 使用大量库存
    try:
        inventory_service.use_ingredient(
            ingredient_id=beef_ing.id,
            quantity=15.0,  # 超过初始库存
            reference_type='test',
            operator_id=head_chef.id
        )
        print("  ✓ 库存使用成功")
    except ValueError as e:
        print(f"  ✗ 库存不足: {e}")
        
        # 手动调整库存来演示预警
        print("  手动调整库存到低于阈值...")
        inventory = inventory_service.get_inventory_by_ingredient(beef_ing.id)
        inventory.current_quantity = 5.0  # 低于最低库存10.0
        db.commit()
        db.refresh(inventory)
    
    # 再次检查并触发预警
    inventory = inventory_service.get_inventory_by_ingredient(beef_ing.id)
    if inventory.is_low_stock():
        print(f"  ✓ 库存已低于阈值: {inventory.current_quantity} {beef_ing.unit}")
        
        # 检查是否创建了采购待办
        print_subheader("检查自动创建的采购待办")
        pending_todos = todo_service.get_pending_todos(exec_chef.id)
        purchase_todos = [t for t in pending_todos if t.category == '采购管理']
        
        if purchase_todos:
            print(f"  ✓ 发现 {len(purchase_todos)} 个采购待办")
            for todo in purchase_todos:
                print(f"    - [{todo.get_priority_name()}] {todo.title}")
        else:
            print("  - 无采购待办（需要实际使用触发）")


def demonstrate_todo_management(db: Session, sample_data: dict):
    """演示待办事项管理"""
    print_header("待办事项管理演示")
    
    todo_service = TodoService(db)
    users = sample_data['users']
    
    junior_chef = users['junior_chef1']
    senior_chef = users['senior_chef1']
    
    print_subheader("创建自定义待办")
    
    # 创建一个待办
    todo = todo_service.create_todo(
        user_id=junior_chef.id,
        title='检查食材新鲜度',
        description='每日例行检查所有食材的新鲜度',
        priority=2,
        category='日常工作'
    )
    print(f"  ✓ 创建待办: {todo.title}")
    
    print_subheader("更新待办状态")
    
    # 标记为进行中
    updated = todo_service.update_todo_status(
        todo.id, 'in_progress', junior_chef.id
    )
    print(f"  ✓ 状态更新: {updated.get_status_name()}")
    
    # 标记为完成
    updated = todo_service.update_todo_status(
        todo.id, 'completed', junior_chef.id, '已完成检查'
    )
    print(f"  ✓ 状态更新: {updated.get_status_name()}")
    
    print_subheader("待办统计")
    
    # 获取统计
    stats = todo_service.get_todo_statistics(junior_chef.id)
    print(f"  总待办: {stats['total']}")
    print(f"  待处理: {stats['pending']}")
    print(f"  进行中: {stats['in_progress']}")
    print(f"  已完成: {stats['completed']}")
    print(f"  完成率: {stats['completion_rate']:.1f}%")
    
    print_subheader("待办分配")
    
    # 创建一个待办并分配
    todo_to_assign = todo_service.create_todo(
        user_id=senior_chef.id,
        title='培训新员工',
        description='培训新厨师熟悉厨房流程',
        priority=2,
        category='管理工作'
    )
    
    # 高级厨师分配给初级厨师
    try:
        assignment = todo_service.assign_todo(
            todo_id=todo_to_assign.id,
            assigned_to=junior_chef.id,
            assigned_by=senior_chef.id,
            notes='请熟悉流程后完成'
        )
        print(f"  ✓ 分配成功: {todo_to_assign.title}")
        print(f"    分配者: {senior_chef.full_name}")
        print(f"    接收者: {junior_chef.full_name}")
    except ValueError as e:
        print(f"  ✗ 分配失败: {e}")


def main():
    """主函数"""
    print("=" * 60)
    print("  餐厅后厨管理系统 - 增强版演示")
    print("=" * 60)
    print(f"\n  今天: {date.today().strftime('%Y-%m-%d')}")
    print(f"  当前时间: {datetime.now().strftime('%H:%M:%S')}")
    
    # 初始化数据库
    print("\n初始化数据库...")
    init_db()
    
    # 创建数据库会话
    db = SessionLocal()
    
    try:
        # 检查是否已有数据
        existing_users = db.query(User).first()
        
        if not existing_users:
            # 创建示例数据
            sample_data = create_enhanced_sample_data(db)
        else:
            print("\n数据库已有数据，跳过示例数据创建")
            # 加载现有数据
            sample_data = {
                'users': {u.username: u for u in db.query(User).all()},
                'ingredients': {i.name: i for i in db.query(Ingredient).all()},
                'dishes': {d.name: d for d in db.query(Dish).all()}
            }
        
        # 演示各功能模块
        print("\n" + "=" * 60)
        print("  开始功能演示")
        print("=" * 60)
        
        # 1. 自动通知与待办事项
        demonstrate_auto_notifications(db, sample_data)
        
        # 2. 强制查重
        demonstrate_duplicate_check(db, sample_data)
        
        # 3. 预算管控
        demonstrate_budget_control(db, sample_data)
        
        # 4. 库存预警
        demonstrate_inventory_alert(db, sample_data)
        
        # 5. 待办管理
        demonstrate_todo_management(db, sample_data)
        
        print("\n" + "=" * 60)
        print("  演示完成！")
        print("=" * 60)
        
        print("\n系统改进总结:")
        print("  ✓ 自动调度: 后台任务调度器 (APScheduler)")
        print("  ✓ 自动预警: 库存/预算不足自动触发通知和待办")
        print("  ✓ 强制查重: 相似度超过90%阻止提交，需行政总厨强制提交")
        print("  ✓ 待办模块: 完整的待办事项管理，自动创建待办")
        print("  ✓ 自动提醒: 关键操作自动发送站内通知")
        print("  ✓ 邮件服务: 支持邮件发送模块")
        
    except Exception as e:
        print(f"\n错误: {e}")
        import traceback
        traceback.print_exc()
        db.rollback()
    finally:
        db.close()
    
    print("\n程序结束")


if __name__ == '__main__':
    main()
