import os

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'kitchen-management-secret-key'
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or 'sqlite:///kitchen.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # 邮件配置（用于消息通知）
    MAIL_SERVER = os.environ.get('MAIL_SERVER') or 'smtp.example.com'
    MAIL_PORT = int(os.environ.get('MAIL_PORT') or 587)
    MAIL_USE_TLS = os.environ.get('MAIL_USE_TLS') or True
    MAIL_USERNAME = os.environ.get('MAIL_USERNAME') or 'admin@restaurant.com'
    MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD') or 'password'
    MAIL_DEFAULT_SENDER = os.environ.get('MAIL_DEFAULT_SENDER') or 'admin@restaurant.com'
    
    # 系统配置
    DEFAULT_ORDER_PREP_TIME = 30  # 默认订单备餐时间（分钟）
    LOW_STOCK_THRESHOLD = 10  # 低库存阈值
    BUDGET_WARNING_THRESHOLD = 0.9  # 预算预警阈值（90%）
    EQUIPMENT_MIN_BOOKING_TIME = 15  # 设备最少预约时间（分钟）
    EQUIPMENT_MAX_BOOKING_TIME = 120  # 设备最多预约时间（分钟）
    
    # 厨师级别配置
    CHEF_LEVELS = {
        'junior': {'name': '初级厨师', 'equipment_priority': 1, 'can_book_special': False},
        'senior': {'name': '高级厨师', 'equipment_priority': 2, 'can_book_special': False},
        'head': {'name': '主厨', 'equipment_priority': 3, 'can_book_special': True},
        'executive': {'name': '行政总厨', 'equipment_priority': 4, 'can_book_special': True}
    }
    
    # 订单状态
    ORDER_STATUS = {
        'pending': '待处理',
        'preparing': '备菜中',
        'cooking': '烹饪中',
        'ready': '已出餐',
        'delivered': '已送达',
        'cancelled': '已取消'
    }
    
    # 新菜审核状态
    NEW_DISH_STATUS = {
        'draft': '草稿',
        'submitted': '已提交',
        'reviewing': '审核中',
        'approved': '已通过',
        'rejected': '已拒绝'
    }
    
    # 设备类型
    EQUIPMENT_TYPES = {
        'stove': '灶台',
        'oven': '烤箱',
        'fryer': '炸锅',
        'grill': '烤架'
    }
    
    # 新菜查重配置
    DISH_DUPLICATE_WARNING_THRESHOLD = 0.7  # 查重警告阈值（70%）
    DISH_DUPLICATE_BLOCK_THRESHOLD = 0.9  # 查重阻止阈值（90%）
    
    # 通知提醒配置
    NOTIFICATION_URGENT_MINUTES = 10  # 紧急催菜时间（分钟）
    NOTIFICATION_MEAL_PREP_DEADLINE_MINUTES = 30  # 备餐截止提醒时间（分钟）
    NOTIFICATION_EQUIPMENT_REMINDER_MINUTES = 15  # 设备预约提醒时间（分钟）
    NOTIFICATION_LOW_STOCK_REPEAT_MINUTES = 30  # 低库存重复提醒间隔（分钟）
    NOTIFICATION_BUDGET_WARNING_REPEAT_HOURS = 1  # 预算预警重复提醒间隔（小时）
