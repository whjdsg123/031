"""
后台任务调度模块
使用APScheduler实现定时任务调度
"""

from datetime import datetime, timedelta, date
from typing import Optional
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger
from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.executors.pool import ThreadPoolExecutor, ProcessPoolExecutor
import logging

from database import engine, SessionLocal
from config import Config
from services.inventory_service import InventoryService
from services.budget_service import BudgetService
from services.order_service import OrderService
from services.notification_service import NotificationService
from services.equipment_service import EquipmentService
from models.inventory import Inventory
from models.budget import Budget
from models.order import Order, OrderItem
from models.equipment import EquipmentBooking
from models.user import User

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class KitchenScheduler:
    """后厨管理系统调度器"""
    
    _instance = None
    _scheduler = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        if self._scheduler is None:
            self._setup_scheduler()
    
    def _setup_scheduler(self):
        """设置调度器"""
        jobstores = {
            'default': SQLAlchemyJobStore(engine=engine)
        }
        
        executors = {
            'default': ThreadPoolExecutor(20),
            'processpool': ProcessPoolExecutor(5)
        }
        
        job_defaults = {
            'coalesce': False,
            'max_instances': 3,
            'misfire_grace_time': 60  # 容错时间60秒
        }
        
        self._scheduler = BackgroundScheduler(
            jobstores=jobstores,
            executors=executors,
            job_defaults=job_defaults,
            timezone='Asia/Shanghai'
        )
        
        logger.info("调度器初始化完成")
    
    def start(self):
        """启动调度器"""
        if not self._scheduler.running:
            self._scheduler.start()
            logger.info("调度器已启动")
            
            # 注册定时任务
            self._register_jobs()
    
    def shutdown(self, wait=True):
        """关闭调度器"""
        if self._scheduler.running:
            self._scheduler.shutdown(wait=wait)
            logger.info("调度器已关闭")
    
    def _register_jobs(self):
        """注册定时任务"""
        
        # 1. 每5分钟检查低库存
        self._scheduler.add_job(
            func=self._check_low_stock_job,
            trigger=IntervalTrigger(minutes=5),
            id='check_low_stock',
            name='检查低库存',
            replace_existing=True
        )
        logger.info("已注册任务: 检查低库存 (每5分钟)")
        
        # 2. 每10分钟检查预算预警
        self._scheduler.add_job(
            func=self._check_budget_warning_job,
            trigger=IntervalTrigger(minutes=10),
            id='check_budget_warning',
            name='检查预算预警',
            replace_existing=True
        )
        logger.info("已注册任务: 检查预算预警 (每10分钟)")
        
        # 3. 每分钟检查订单催菜
        self._scheduler.add_job(
            func=self._check_order_urgent_job,
            trigger=IntervalTrigger(minutes=1),
            id='check_order_urgent',
            name='检查订单催菜',
            replace_existing=True
        )
        logger.info("已注册任务: 检查订单催菜 (每分钟)")
        
        # 4. 每分钟检查备餐截止提醒
        self._scheduler.add_job(
            func=self._check_meal_prep_deadline_job,
            trigger=IntervalTrigger(minutes=1),
            id='check_meal_prep_deadline',
            name='检查备餐截止',
            replace_existing=True
        )
        logger.info("已注册任务: 检查备餐截止 (每分钟)")
        
        # 5. 每15分钟检查设备预约提醒
        self._scheduler.add_job(
            func=self._check_equipment_reminder_job,
            trigger=IntervalTrigger(minutes=15),
            id='check_equipment_reminder',
            name='检查设备预约提醒',
            replace_existing=True
        )
        logger.info("已注册任务: 检查设备预约提醒 (每15分钟)")
        
        # 6. 每小时检查新菜待审核提醒
        self._scheduler.add_job(
            func=self._check_new_dish_review_job,
            trigger=IntervalTrigger(hours=1),
            id='check_new_dish_review',
            name='检查新菜待审核',
            replace_existing=True
        )
        logger.info("已注册任务: 检查新菜待审核 (每小时)")
        
        # 7. 每日凌晨生成待办事项
        self._scheduler.add_job(
            func=self._generate_daily_todos_job,
            trigger=CronTrigger(hour=0, minute=1),
            id='generate_daily_todos',
            name='生成每日待办',
            replace_existing=True
        )
        logger.info("已注册任务: 生成每日待办 (每日00:01)")
    
    def _check_low_stock_job(self):
        """检查低库存任务"""
        logger.info("执行低库存检查任务...")
        
        db = SessionLocal()
        try:
            inventory_service = InventoryService(db)
            notification_service = NotificationService(db)
            
            low_stock_items = inventory_service.get_low_stock_items()
            
            for inventory in low_stock_items:
                # 检查是否最近30分钟内已发送过预警
                recent_notifications = db.query('notifications').filter(
                    'notifications.reference_type = :type AND '
                    'notifications.reference_id = :ref_id AND '
                    'notifications.created_at >= :time'
                ).params(
                    type='ingredient',
                    ref_id=inventory.ingredient_id,
                    time=datetime.utcnow() - timedelta(minutes=30)
                ).count() if hasattr(db, 'query') else 0
                
                if recent_notifications == 0:
                    notifications = notification_service.send_low_stock_notification(inventory)
                    logger.info(f"发送低库存预警: {inventory.ingredient.name}, 当前库存: {inventory.current_quantity}")
            
            db.commit()
        except Exception as e:
            logger.error(f"低库存检查任务失败: {e}")
            db.rollback()
        finally:
            db.close()
    
    def _check_budget_warning_job(self):
        """检查预算预警任务"""
        logger.info("执行预算预警检查任务...")
        
        db = SessionLocal()
        try:
            budget_service = BudgetService(db)
            notification_service = NotificationService(db)
            
            today = date.today()
            budgets = db.query(Budget).filter(
                Budget.budget_date == today
            ).all()
            
            for budget in budgets:
                usage_percentage = budget.get_usage_percentage()
                
                if usage_percentage >= Config.BUDGET_WARNING_THRESHOLD * 100:
                    # 检查最近1小时内是否已发送预警
                    recent_notifications = db.query('notifications').filter(
                        'notifications.reference_type = :type AND '
                        'notifications.reference_id = :ref_id AND '
                        'notifications.created_at >= :time'
                    ).params(
                        type='budget',
                        ref_id=budget.id,
                        time=datetime.utcnow() - timedelta(hours=1)
                    ).count() if hasattr(db, 'query') else 0
                    
                    if recent_notifications == 0:
                        notifications = notification_service.send_budget_warning_notification(budget)
                        logger.info(f"发送预算预警: {budget.category}, 使用比例: {usage_percentage:.1f}%")
            
            db.commit()
        except Exception as e:
            logger.error(f"预算预警检查任务失败: {e}")
            db.rollback()
        finally:
            db.close()
    
    def _check_order_urgent_job(self):
        """检查订单催菜任务"""
        logger.info("执行订单催菜检查任务...")
        
        db = SessionLocal()
        try:
            order_service = OrderService(db)
            notification_service = NotificationService(db)
            
            # 获取进行中的订单
            pending_orders = db.query(Order).filter(
                Order.status.in_(['pending', 'preparing', 'cooking'])
            ).all()
            
            for order in pending_orders:
                # 检查预计出餐时间是否在10分钟内
                if order.estimated_ready_time:
                    time_diff = order.estimated_ready_time - datetime.utcnow()
                    
                    # 如果预计出餐时间在0-10分钟内
                    if timedelta(minutes=0) <= time_diff <= timedelta(minutes=10):
                        # 检查最近5分钟内是否已发送催菜通知
                        recent_notifications = db.query('notifications').filter(
                            'notifications.reference_type = :type AND '
                            'notifications.reference_id = :ref_id AND '
                            'notifications.created_at >= :time'
                        ).params(
                            type='order',
                            ref_id=order.id,
                            time=datetime.utcnow() - timedelta(minutes=5)
                        ).count() if hasattr(db, 'query') else 0
                        
                        if recent_notifications == 0:
                            notifications = notification_service.send_order_urgent_notification(
                                order, urgency_minutes=int(time_diff.total_seconds()/60)
                            )
                            logger.info(f"发送催菜提醒: 订单 {order.order_number}, 预计出餐时间: {order.estimated_ready_time}")
            
            db.commit()
        except Exception as e:
            logger.error(f"订单催菜检查任务失败: {e}")
            db.rollback()
        finally:
            db.close()
    
    def _check_meal_prep_deadline_job(self):
        """检查备餐截止提醒任务"""
        logger.info("执行备餐截止提醒检查任务...")
        
        db = SessionLocal()
        try:
            notification_service = NotificationService(db)
            
            # 获取进行中的订单项
            pending_items = db.query(OrderItem).filter(
                OrderItem.status.in_(['pending', 'preparing'])
            ).all()
            
            for item in pending_items:
                order = item.order
                if order and order.estimated_ready_time:
                    # 检查备餐截止时间（预计出餐时间前30分钟）
                    deadline_time = order.estimated_ready_time - timedelta(minutes=30)
                    time_diff = deadline_time - datetime.utcnow()
                    
                    # 如果备餐截止时间在0-15分钟内
                    if timedelta(minutes=0) <= time_diff <= timedelta(minutes=15):
                        # 检查最近10分钟内是否已发送提醒
                        recent_notifications = db.query('notifications').filter(
                            'notifications.reference_type = :type AND '
                            'notifications.reference_id = :ref_id AND '
                            'notifications.created_at >= :time'
                        ).params(
                            type='order_item',
                            ref_id=item.id,
                            time=datetime.utcnow() - timedelta(minutes=10)
                        ).count() if hasattr(db, 'query') else 0
                        
                        if recent_notifications == 0:
                            notifications = notification_service.send_meal_prep_deadline_notification(
                                order, minutes_before=30
                            )
                            logger.info(f"发送备餐截止提醒: 订单项 {item.id}")
            
            db.commit()
        except Exception as e:
            logger.error(f"备餐截止提醒检查任务失败: {e}")
            db.rollback()
        finally:
            db.close()
    
    def _check_equipment_reminder_job(self):
        """检查设备预约提醒任务"""
        logger.info("执行设备预约提醒检查任务...")
        
        db = SessionLocal()
        try:
            notification_service = NotificationService(db)
            
            # 获取即将开始的预约（15分钟内）
            now = datetime.utcnow()
            reminder_window = timedelta(minutes=15)
            
            upcoming_bookings = db.query(EquipmentBooking).filter(
                EquipmentBooking.status == 'scheduled',
                EquipmentBooking.start_time >= now,
                EquipmentBooking.start_time <= now + reminder_window
            ).all()
            
            for booking in upcoming_bookings:
                # 检查最近15分钟内是否已发送提醒
                recent_notifications = db.query('notifications').filter(
                    'notifications.reference_type = :type AND '
                    'notifications.reference_id = :ref_id AND '
                    'notifications.created_at >= :time'
                ).params(
                    type='equipment',
                    ref_id=booking.equipment_id,
                    time=datetime.utcnow() - timedelta(minutes=15)
                ).count() if hasattr(db, 'query') else 0
                
                if recent_notifications == 0:
                    notification = notification_service.send_equipment_reminder(
                        booking, minutes_before=15
                    )
                    if notification:
                        logger.info(f"发送设备预约提醒: {booking.equipment.name}, 用户: {booking.user.full_name}")
            
            db.commit()
        except Exception as e:
            logger.error(f"设备预约提醒检查任务失败: {e}")
            db.rollback()
        finally:
            db.close()
    
    def _check_new_dish_review_job(self):
        """检查新菜待审核提醒任务"""
        logger.info("执行新菜待审核提醒检查任务...")
        
        db = SessionLocal()
        try:
            from models.new_dish import NewDishProposal
            from services.new_dish_service import NewDishService
            
            new_dish_service = NewDishService(db)
            pending_proposals = new_dish_service.get_pending_reviews()
            
            if pending_proposals:
                # 获取行政总厨
                executive_chefs = db.query(User).filter(
                    User.chef_level == 'executive',
                    User.is_active == True
                ).all()
                
                for proposal in pending_proposals:
                    # 检查提交时间是否超过24小时
                    if proposal.submitted_at:
                        time_since_submit = datetime.utcnow() - proposal.submitted_at
                        
                        # 如果提交超过24小时，每小时发送提醒
                        if time_since_submit > timedelta(hours=24):
                            logger.info(f"新菜提案待审核超过24小时: {proposal.name}")
                
                logger.info(f"待审核新菜提案数量: {len(pending_proposals)}")
            
            db.commit()
        except Exception as e:
            logger.error(f"新菜待审核提醒检查任务失败: {e}")
            db.rollback()
        finally:
            db.close()
    
    def _generate_daily_todos_job(self):
        """生成每日待办事项任务"""
        logger.info("执行生成每日待办事项任务...")
        
        db = SessionLocal()
        try:
            from models.todo import Todo
            from models.user import User
            
            today = date.today()
            
            # 获取所有活跃用户
            active_users = db.query(User).filter(User.is_active == True).all()
            
            for user in active_users:
                # 根据角色生成不同的待办事项
                todos_to_create = []
                
                # 通用待办事项
                todos_to_create.append({
                    'title': '检查今日订单',
                    'description': '查看今日待处理订单列表',
                    'priority': 2,
                    'category': '日常工作',
                    'due_time': datetime.combine(today, datetime.min.time()) + timedelta(hours=9)
                })
                
                # 根据厨师级别添加特定待办
                if user.chef_level == 'junior':
                    todos_to_create.append({
                        'title': '准备食材',
                        'description': '检查并准备今日所需食材',
                        'priority': 1,
                        'category': '食材准备',
                        'due_time': datetime.combine(today, datetime.min.time()) + timedelta(hours=8)
                    })
                elif user.chef_level == 'senior':
                    todos_to_create.append({
                        'title': '检查菜品质量',
                        'description': '抽查今日出餐菜品质量',
                        'priority': 2,
                        'category': '质量检查',
                        'due_time': datetime.combine(today, datetime.min.time()) + timedelta(hours=12)
                    })
                elif user.chef_level == 'head':
                    todos_to_create.append({
                        'title': '厨房工作安排',
                        'description': '安排今日厨房工作分配',
                        'priority': 3,
                        'category': '管理工作',
                        'due_time': datetime.combine(today, datetime.min.time()) + timedelta(hours=8)
                    })
                elif user.chef_level == 'executive':
                    todos_to_create.append({
                        'title': '审核新菜提案',
                        'description': '检查是否有待审核的新菜提案',
                        'priority': 2,
                        'category': '审核工作',
                        'due_time': datetime.combine(today, datetime.min.time()) + timedelta(hours=10)
                    })
                    todos_to_create.append({
                        'title': '检查预算使用情况',
                        'description': '查看今日各类别预算使用情况',
                        'priority': 2,
                        'category': '预算管理',
                        'due_time': datetime.combine(today, datetime.min.time()) + timedelta(hours=11)
                    })
                
                # 创建待办事项
                for todo_data in todos_to_create:
                    todo = Todo(
                        user_id=user.id,
                        title=todo_data['title'],
                        description=todo_data['description'],
                        priority=todo_data['priority'],
                        category=todo_data['category'],
                        status='pending',
                        due_time=todo_data['due_time'],
                        todo_date=today
                    )
                    db.add(todo)
                
                logger.info(f"为用户 {user.full_name} 生成了 {len(todos_to_create)} 个待办事项")
            
            db.commit()
        except Exception as e:
            logger.error(f"生成每日待办事项任务失败: {e}")
            db.rollback()
        finally:
            db.close()
    
    def add_job(self, func, trigger, id, name, **kwargs):
        """添加一次性任务"""
        if self._scheduler.running:
            self._scheduler.add_job(
                func=func,
                trigger=trigger,
                id=id,
                name=name,
                **kwargs
            )
            logger.info(f"已添加任务: {name}")
    
    def remove_job(self, job_id):
        """移除任务"""
        if self._scheduler.running:
            self._scheduler.remove_job(job_id)
            logger.info(f"已移除任务: {job_id}")
    
    def get_jobs(self):
        """获取所有任务"""
        if self._scheduler.running:
            return self._scheduler.get_jobs()
        return []
    
    def is_running(self):
        """检查调度器是否运行"""
        return self._scheduler.running if self._scheduler else False


# 全局调度器实例
scheduler = KitchenScheduler()


def start_scheduler():
    """启动全局调度器"""
    scheduler.start()


def shutdown_scheduler(wait=True):
    """关闭全局调度器"""
    scheduler.shutdown(wait)
