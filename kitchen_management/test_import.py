#!/usr/bin/env python3
"""测试导入是否正常"""

import sys
import os

# 将当前目录添加到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("测试导入...")

try:
    from sqlalchemy import create_engine
    print("  ✓ SQLAlchemy 导入成功")
except ImportError as e:
    print(f"  ✗ SQLAlchemy 导入失败: {e}")
    sys.exit(1)

try:
    from database import init_db, SessionLocal
    print("  ✓ database 模块导入成功")
except ImportError as e:
    print(f"  ✗ database 模块导入失败: {e}")
    sys.exit(1)

try:
    from models.user import User
    from models.ingredient import Ingredient
    from models.dish import Dish, DishIngredient
    from models.order import Order, OrderItem
    from models.inventory import Inventory, InventoryTransaction
    from models.budget import Budget, BudgetTransaction
    from models.new_dish import NewDishProposal, NewDishIngredient
    from models.equipment import Equipment, EquipmentBooking, EquipmentUsage
    from models.notification import Notification, Message
    print("  ✓ models 模块导入成功")
except ImportError as e:
    print(f"  ✗ models 模块导入失败: {e}")
    sys.exit(1)

try:
    from services.order_service import OrderService
    from services.inventory_service import InventoryService
    from services.budget_service import BudgetService
    from services.new_dish_service import NewDishService
    from services.equipment_service import EquipmentService
    from services.notification_service import NotificationService
    print("  ✓ services 模块导入成功")
except ImportError as e:
    print(f"  ✗ services 模块导入失败: {e}")
    sys.exit(1)

try:
    from config import Config
    print("  ✓ config 模块导入成功")
except ImportError as e:
    print(f"  ✗ config 模块导入失败: {e}")
    sys.exit(1)

print("\n所有模块导入成功！")
print("\n配置信息:")
print(f"  数据库URI: {Config.SQLALCHEMY_DATABASE_URI}")
print(f"  厨师级别: {Config.CHEF_LEVELS}")
print(f"  订单状态: {Config.ORDER_STATUS}")
print(f"  设备类型: {Config.EQUIPMENT_TYPES}")

print("\n初始化数据库...")
init_db()
print("  ✓ 数据库初始化成功")

print("\n测试完成！")
