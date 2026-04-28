#!/usr/bin/env python3
"""
餐厅后厨管理系统
支持菜品全流程管理、食材预算管控、厨师创新菜审核、设备预约、消息通知等功能
"""

import sys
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

# 导入服务
from services.order_service import OrderService
from services.inventory_service import InventoryService
from services.budget_service import BudgetService
from services.new_dish_service import NewDishService
from services.equipment_service import EquipmentService
from services.notification_service import NotificationService


def create_sample_data(db: Session):
    """创建示例数据"""
    print("创建示例数据...")
    
    # 1. 创建用户（厨师）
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
    
    print(f"  创建了 {len(created_users)} 个用户")
    
    # 2. 创建食材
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
        
        # 创建初始库存
        inventory = Inventory(
            ingredient_id=ingredient.id,
            current_quantity=ingredient.min_stock * 2,  # 初始库存为最低库存的2倍
            min_quantity=ingredient.min_stock
        )
        db.add(inventory)
    
    print(f"  创建了 {len(created_ingredients)} 种食材和初始库存")
    
    # 3. 创建菜品和配方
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
        },
        {
            'name': '清炒西兰花',
            'category': '热菜',
            'price': 28.0,
            'prep_time': 5,
            'cook_time': 5,
            'description': '新鲜西兰花，清炒保留营养',
            'ingredients': [
                ('西兰花', 0.4, '切朵'),
                ('生抽', 0.01, '调味'),
                ('食用油', 0.02, '烹饪')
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
    
    print(f"  创建了 {len(created_dishes)} 道菜品和配方")
    
    # 4. 创建今日预算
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
    
    print(f"  创建了 {len(budget_categories)} 个类别预算")
    
    # 5. 创建设备（灶台和烤箱）
    equipments = [
        {'name': '主灶台1号', 'equipment_type': 'stove', 'code': 'STOVE-001', 'location': '主厨房A区', 'is_special': False, 'min_chef_level': 'junior', 'energy_consumption_rate': 0.5},
        {'name': '主灶台2号', 'equipment_type': 'stove', 'code': 'STOVE-002', 'location': '主厨房A区', 'is_special': False, 'min_chef_level': 'junior', 'energy_consumption_rate': 0.5},
        {'name': '专用炒灶', 'equipment_type': 'stove', 'code': 'STOVE-SPECIAL', 'location': 'VIP厨房', 'is_special': True, 'min_chef_level': 'head', 'energy_consumption_rate': 0.8},
        {'name': '大型烤箱1号', 'equipment_type': 'oven', 'code': 'OVEN-001', 'location': '主厨房B区', 'is_special': False, 'min_chef_level': 'senior', 'energy_consumption_rate': 1.2},
        {'name': '专用烤箱', 'equipment_type': 'oven', 'code': 'OVEN-SPECIAL', 'location': '西点房', 'is_special': True, 'min_chef_level': 'head', 'energy_consumption_rate': 1.5}
    ]
    
    for eq_data in equipments:
        equipment = Equipment(**eq_data)
        db.add(equipment)
    
    print(f"  创建了 {len(equipments)} 台设备")
    
    db.commit()
    print("\n示例数据创建完成！")
    
    return {
        'users': created_users,
        'ingredients': created_ingredients,
        'dishes': created_dishes
    }


def demonstrate_workflow(db: Session, sample_data: dict):
    """演示系统工作流程"""
    print("\n" + "=" * 60)
    print("系统功能演示")
    print("=" * 60)
    
    # 初始化服务
    order_service = OrderService(db)
    inventory_service = InventoryService(db)
    budget_service = BudgetService(db)
    new_dish_service = NewDishService(db)
    equipment_service = EquipmentService(db)
    notification_service = NotificationService(db)
    
    users = sample_data['users']
    dishes = sample_data['dishes']
    
    # 1. 订单流程演示
    print("\n【1. 订单全流程管理演示】")
    print("-" * 40)
    
    # 创建订单
    print("\n创建新订单...")
    dish_items = [
        {'dish_id': dishes['红烧牛肉'].id, 'quantity': 2, 'special_requests': '少辣'},
        {'dish_id': dishes['清蒸鲈鱼'].id, 'quantity': 1, 'special_requests': ''},
        {'dish_id': dishes['清炒西兰花'].id, 'quantity': 1, 'special_requests': ''}
    ]
    
    order = order_service.create_order(
        table_number='A08',
        customer_name='张先生',
        dish_items=dish_items,
        notes='客户赶时间，请尽快出餐'
    )
    
    print(f"  订单号: {order.order_number}")
    print(f"  桌号: {order.table_number}")
    print(f"  总金额: ¥{order.total_amount:.2f}")
    print(f"  状态: {order.get_status_name()}")
    
    # 下单时冻结预算
    print("\n下单后冻结预算...")
    for item in order.items:
        try:
            budget = budget_service.freeze_budget_for_order_item(item)
            if budget:
                dish_cost = budget_service.calculate_dish_cost(item.dish, item.quantity)
                print(f"    {item.dish.name}: 冻结 ¥{dish_cost:.2f} (类别: {item.dish.category})")
        except ValueError as e:
            print(f"    预算冻结失败: {e}")
    
    # 查看预算状态
    print("\n热菜类别预算状态:")
    budget_status = budget_service.get_budget_status('热菜')
    print(f"  分配预算: ¥{budget_status['allocated']:.2f}")
    print(f"  已冻结: ¥{budget_status['frozen']:.2f}")
    print(f"  已使用: ¥{budget_status['used']:.2f}")
    print(f"  可用: ¥{budget_status['available']:.2f}")
    
    # 开始备菜
    print("\n厨师开始备菜...")
    senior_chef = users['senior_chef1']
    
    for item in order.items:
        try:
            updated_item = order_service.start_preparing(item.id, senior_chef.id)
            print(f"    {item.dish.name}: 状态变更为 {updated_item.get_status_name()} (分配给: {senior_chef.full_name})")
        except ValueError as e:
            print(f"    备菜失败: {e}")
    
    # 领料（使用预算）
    print("\n领料出库（比对库存与预算）...")
    for item in order.items:
        try:
            # 检查库存
            for dish_ing in item.dish.ingredients:
                available, current, shortage = inventory_service.check_ingredient_availability(
                    dish_ing.ingredient_id, dish_ing.quantity * item.quantity
                )
                if not available:
                    print(f"    警告: {dish_ing.ingredient.name} 库存不足！当前: {current}, 需要: {dish_ing.quantity * item.quantity}")
            
            # 使用预算
            budget = budget_service.use_budget_for_material_issue(item)
            if budget:
                print(f"    {item.dish.name}: 预算使用成功")
        except ValueError as e:
            print(f"    领料失败: {e}")
    
    # 开始烹饪
    print("\n开始烹饪...")
    for item in order.items:
        try:
            updated_item = order_service.start_cooking(item.id)
            print(f"    {item.dish.name}: 状态变更为 {updated_item.get_status_name()}")
        except ValueError as e:
            print(f"    烹饪开始失败: {e}")
    
    # 完成菜品
    print("\n完成菜品烹饪...")
    for item in order.items:
        try:
            updated_item = order_service.complete_dish(item.id)
            print(f"    {item.dish.name}: 状态变更为 {updated_item.get_status_name()}")
        except ValueError as e:
            print(f"    完成失败: {e}")
    
    # 订单送达
    print("\n订单送达...")
    try:
        delivered_order = order_service.deliver_order(order.id)
        print(f"  订单 {delivered_order.order_number} 状态: {delivered_order.get_status_name()}")
    except ValueError as e:
        print(f"  送达失败: {e}")
    
    # 2. 设备预约演示
    print("\n【2. 设备预约演示】")
    print("-" * 40)
    
    # 获取可用设备
    print("\n获取可用灶台...")
    available_stoves = equipment_service.get_available_equipment('stove', senior_chef)
    for stove in available_stoves:
        print(f"  - {stove.name} (编码: {stove.code}, 位置: {stove.location})")
    
    # 创建预约
    print("\n创建设备预约...")
    stove = available_stoves[0]
    start_time = datetime.utcnow() + timedelta(minutes=30)
    end_time = start_time + timedelta(minutes=45)
    
    try:
        booking = equipment_service.create_booking(
            equipment_id=stove.id,
            user_id=senior_chef.id,
            start_time=start_time,
            end_time=end_time,
            notes='用于红烧牛肉烹饪'
        )
        print(f"  预约成功: {stove.name}")
        print(f"  时间: {booking.start_time.strftime('%H:%M')} - {booking.end_time.strftime('%H:%M')}")
        print(f"  时长: {booking.get_duration_minutes()} 分钟")
    except ValueError as e:
        print(f"  预约失败: {e}")
    
    # 3. 新菜提案演示
    print("\n【3. 厨师创新菜认领与审核演示】")
    print("-" * 40)
    
    # 厨师创建新菜提案
    print("\n厨师提交新菜提案...")
    junior_chef = users['junior_chef1']
    beef_ing = sample_data['ingredients']['新鲜牛肉']
    potato_ing = sample_data['ingredients']['土豆']
    
    try:
        proposal = new_dish_service.create_proposal(
            name='创意土豆炖牛腩',
            category='热菜',
            suggested_price=98.0,
            prep_time=20,
            cook_time=90,
            description='创新做法，加入秘制酱料，口感更丰富',
            cooking_method='先煎后炖，慢火炖煮90分钟',
            presentation='配以新鲜蔬菜点缀，装盘精美',
            submitter_id=junior_chef.id,
            ingredients=[
                {'ingredient_id': beef_ing.id, 'quantity': 0.6, 'notes': '切块，焯水'},
                {'ingredient_id': potato_ing.id, 'quantity': 0.4, 'notes': '切滚刀块'}
            ]
        )
        print(f"  提案创建成功: {proposal.name}")
        print(f"  提案编号: {proposal.proposal_number}")
        print(f"  状态: {proposal.get_status_name()}")
        
        # 提交审核
        print("\n提交审核（系统自动查重）...")
        submitted_proposal = new_dish_service.submit_proposal(proposal.id)
        print(f"  查重相似度: {submitted_proposal.similarity_score:.0%}")
        print(f"  查重结果: {submitted_proposal.duplicate_check_result}")
        print(f"  状态: {submitted_proposal.get_status_name()}")
        
        # 行政总厨审核
        print("\n行政总厨审核...")
        exec_chef = users['admin']
        reviewed_proposal = new_dish_service.start_review(submitted_proposal.id, exec_chef.id)
        print(f"  审核人: {exec_chef.full_name}")
        print(f"  状态: {reviewed_proposal.get_status_name()}")
        
        # 审核通过
        print("\n审核通过，添加到菜单...")
        new_dish = new_dish_service.approve_proposal(
            reviewed_proposal.id,
            review_comments='创意不错，口感应该很好，同意上线'
        )
        print(f"  新菜已上线: {new_dish.name}")
        print(f"  价格: ¥{new_dish.price:.2f}")
        
    except ValueError as e:
        print(f"  操作失败: {e}")
    
    # 4. 消息通知演示
    print("\n【4. 消息通知与待办提醒演示】")
    print("-" * 40)
    
    # 发送通知
    print("\n发送催菜提醒...")
    try:
        notifications = notification_service.send_order_urgent_notification(order, urgency_minutes=5)
        for notif in notifications[:3]:
            print(f"  发送给: {notif.user.full_name}, 优先级: {'紧急' if notif.is_urgent() else '普通'}")
    except Exception as e:
        print(f"  发送失败: {e}")
    
    # 获取未读通知
    print("\n查看用户未读通知...")
    for user in users.values():
        unread_count = notification_service.get_unread_count(user.id)
        if unread_count > 0:
            print(f"  {user.full_name}: {unread_count} 条未读通知")
    
    # 标记为已读
    print("\n标记通知为已读...")
    for user in users.values():
        unread = notification_service.get_user_notifications(user.id, is_read=False, limit=5)
        for notif in unread:
            notification_service.mark_notification_as_read(notif.id, user.id)
    print("  已将所有未读通知标记为已读")
    
    print("\n" + "=" * 60)
    print("系统演示完成！")
    print("=" * 60)


def main():
    """主函数"""
    print("餐厅后厨管理系统")
    print("=" * 60)
    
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
            sample_data = create_sample_data(db)
        else:
            print("\n数据库已有数据，跳过示例数据创建")
            # 加载现有数据
            sample_data = {
                'users': {u.username: u for u in db.query(User).all()},
                'ingredients': {i.name: i for i in db.query(Ingredient).all()},
                'dishes': {d.name: d for d in db.query(Dish).all()}
            }
        
        # 演示系统功能
        demonstrate_workflow(db, sample_data)
        
    except Exception as e:
        print(f"\n错误: {e}")
        import traceback
        traceback.print_exc()
        db.rollback()
    finally:
        db.close()
    
    print("\n系统运行结束")


if __name__ == '__main__':
    main()
