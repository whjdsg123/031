"""
邮件发送服务
支持通过SMTP发送邮件通知
"""

import smtplib
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.header import Header
from email.utils import formataddr
from datetime import datetime
from typing import List, Optional, Dict
from sqlalchemy.orm import Session

from config import Config
from models.user import User
from models.notification import Notification
from models.order import Order
from models.inventory import Inventory
from models.budget import Budget
from models.new_dish import NewDishProposal
from models.equipment import EquipmentBooking

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class EmailService:
    """邮件发送服务"""
    
    def __init__(self, db: Session = None):
        self.db = db
        self.smtp_server = Config.MAIL_SERVER
        self.smtp_port = Config.MAIL_PORT
        self.use_tls = Config.MAIL_USE_TLS
        self.username = Config.MAIL_USERNAME
        self.password = Config.MAIL_PASSWORD
        self.default_sender = Config.MAIL_DEFAULT_SENDER
    
    def _create_smtp_connection(self) -> smtplib.SMTP:
        """创建SMTP连接"""
        try:
            if self.smtp_port == 465:
                # SSL连接
                server = smtplib.SMTP_SSL(self.smtp_server, self.smtp_port)
            else:
                # 普通连接
                server = smtplib.SMTP(self.smtp_server, self.smtp_port)
                if self.use_tls:
                    server.starttls()
            
            # 登录（如果需要）
            if self.username and self.password:
                server.login(self.username, self.password)
            
            return server
        except Exception as e:
            logger.error(f"创建SMTP连接失败: {e}")
            raise
    
    def send_email(self, to_email: str, subject: str, body: str,
                    cc_emails: List[str] = None,
                    html_body: str = None,
                    sender_name: str = None) -> bool:
        """
        发送邮件
        
        Args:
            to_email: 收件人邮箱
            subject: 邮件主题
            body: 纯文本内容
            cc_emails: 抄送人列表
            html_body: HTML格式内容（可选）
            sender_name: 发件人名称
            
        Returns:
            是否发送成功
        """
        try:
            # 创建消息
            msg = MIMEMultipart('alternative')
            msg['From'] = formataddr(
                (sender_name or '餐厅后厨管理系统', self.default_sender)
            )
            msg['To'] = to_email
            msg['Subject'] = Header(subject, 'utf-8')
            
            if cc_emails:
                msg['Cc'] = ', '.join(cc_emails)
            
            # 添加纯文本内容
            msg.attach(MIMEText(body, 'plain', 'utf-8'))
            
            # 添加HTML内容（如果有）
            if html_body:
                msg.attach(MIMEText(html_body, 'html', 'utf-8'))
            
            # 发送邮件
            server = self._create_smtp_connection()
            
            # 构建收件人列表
            recipients = [to_email]
            if cc_emails:
                recipients.extend(cc_emails)
            
            server.sendmail(self.default_sender, recipients, msg.as_string())
            server.quit()
            
            logger.info(f"邮件发送成功: 收件人={to_email}, 主题={subject}")
            return True
            
        except Exception as e:
            logger.error(f"邮件发送失败: {e}")
            return False
    
    def send_notification_email(self, notification: Notification) -> bool:
        """
        发送通知邮件
        """
        if not notification.user.email:
            logger.warning(f"用户 {notification.user.full_name} 没有设置邮箱")
            return False
        
        # 构建邮件内容
        priority_text = {1: '普通', 2: '重要', 3: '紧急'}.get(notification.priority, '普通')
        
        subject = f"[{priority_text}] {notification.title}"
        
        body = f"""
尊敬的 {notification.user.full_name}：

您收到一条新的系统通知：

【{notification.title}】
{notification.message}

通知类型：{notification.notification_type}
通知时间：{notification.created_at.strftime('%Y-%m-%d %H:%M:%S')}

此邮件由系统自动发送，请勿回复。

餐厅后厨管理系统
{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
"""
        
        success = self.send_email(
            to_email=notification.user.email,
            subject=subject,
            body=body
        )
        
        if success and self.db:
            # 更新通知的邮件发送状态
            notification.email_sent = True
            self.db.commit()
        
        return success
    
    def send_order_urgent_email(self, order: Order, users: List[User]) -> int:
        """
        发送催菜邮件
        """
        sent_count = 0
        
        for user in users:
            if not user.email:
                continue
            
            subject = f"【紧急】订单 {order.order_number} 催菜提醒"
            
            body = f"""
尊敬的 {user.full_name}：

订单 {order.order_number}（桌号：{order.table_number}）需要紧急处理！

订单详情：
- 桌号：{order.table_number}
- 客户：{order.customer_name or '未知'}
- 总金额：¥{order.total_amount:.2f}
- 当前状态：{order.get_status_name()}
- 预计出餐时间：{order.estimated_ready_time.strftime('%Y-%m-%d %H:%M:%S') if order.estimated_ready_time else '未设置'}

订单备注：{order.notes or '无'}

请尽快处理此订单！

此邮件由系统自动发送，请勿回复。

餐厅后厨管理系统
{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
"""
            
            if self.send_email(to_email=user.email, subject=subject, body=body):
                sent_count += 1
        
        return sent_count
    
    def send_low_stock_email(self, inventory: Inventory, users: List[User]) -> int:
        """
        发送低库存预警邮件
        """
        sent_count = 0
        ingredient = inventory.ingredient
        
        for user in users:
            if not user.email:
                continue
            
            subject = f"【预警】食材库存不足：{ingredient.name}"
            
            body = f"""
尊敬的 {user.full_name}：

系统检测到以下食材库存不足，请及时采购：

食材详情：
- 食材名称：{ingredient.name}
- 食材类别：{ingredient.category}
- 库存单位：{ingredient.unit}
- 当前库存：{inventory.current_quantity} {ingredient.unit}
- 最低库存：{inventory.min_quantity} {ingredient.unit}
- 供应商：{ingredient.supplier or '未指定'}

建议：请尽快补充 {ingredient.name} 的库存，以免影响正常运营。

此邮件由系统自动发送，请勿回复。

餐厅后厨管理系统
{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
"""
            
            if self.send_email(to_email=user.email, subject=subject, body=body):
                sent_count += 1
        
        return sent_count
    
    def send_budget_warning_email(self, budget: Budget, users: List[User]) -> int:
        """
        发送预算预警邮件
        """
        sent_count = 0
        usage_percentage = budget.get_usage_percentage()
        
        for user in users:
            if not user.email:
                continue
            
            subject = f"【预警】{budget.category} 预算使用预警"
            
            body = f"""
尊敬的 {user.full_name}：

【{budget.category}】类别今日预算使用已达预警线！

预算详情：
- 日期：{budget.budget_date.strftime('%Y-%m-%d')}
- 类别：{budget.category}
- 分配预算：¥{budget.daily_allocated:.2f}
- 已使用：¥{budget.daily_used:.2f}
- 已冻结：¥{budget.daily_frozen:.2f}
- 可用预算：¥{budget.get_available_budget():.2f}
- 使用比例：{usage_percentage:.1f}%

提醒：请控制后续采购，避免超出预算！

此邮件由系统自动发送，请勿回复。

餐厅后厨管理系统
{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
"""
            
            if self.send_email(to_email=user.email, subject=subject, body=body):
                sent_count += 1
        
        return sent_count
    
    def send_new_dish_review_email(self, proposal: NewDishProposal, 
                                     users: List[User]) -> int:
        """
        发送新菜审核邮件
        """
        sent_count = 0
        
        for user in users:
            if not user.email:
                continue
            
            subject = f"【通知】新菜提案待审核：{proposal.name}"
            
            body = f"""
尊敬的 {user.full_name}：

有新的新菜提案等待您审核：

提案详情：
- 提案编号：{proposal.proposal_number}
- 菜品名称：{proposal.name}
- 菜品类别：{proposal.category}
- 建议价格：¥{proposal.suggested_price:.2f}
- 提交人：{proposal.submitter.full_name}
- 提交时间：{proposal.submitted_at.strftime('%Y-%m-%d %H:%M:%S') if proposal.submitted_at else '未提交'}
- 查重相似度：{proposal.similarity_score:.0%}

菜品描述：{proposal.description or '无'}
烹饪方法：{proposal.cooking_method or '无'}
装盘建议：{proposal.presentation or '无'}

请及时登录系统进行审核！

此邮件由系统自动发送，请勿回复。

餐厅后厨管理系统
{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
"""
            
            if self.send_email(to_email=user.email, subject=subject, body=body):
                sent_count += 1
        
        return sent_count
    
    def send_equipment_reminder_email(self, booking: EquipmentBooking) -> bool:
        """
        发送设备预约提醒邮件
        """
        user = booking.user
        equipment = booking.equipment
        
        if not user.email:
            return False
        
        subject = f"【提醒】设备预约即将开始：{equipment.name}"
        
        body = f"""
尊敬的 {user.full_name}：

您预约的设备即将开始使用，请准时前往：

预约详情：
- 设备名称：{equipment.name}
- 设备类型：{equipment.get_type_name()}
- 设备位置：{equipment.location}
- 预约时间：{booking.start_time.strftime('%Y-%m-%d %H:%M')} - {booking.end_time.strftime('%H:%M')}
- 预约时长：{booking.get_duration_minutes()} 分钟
- 备注：{booking.notes or '无'}

请提前准备，准时使用设备。

此邮件由系统自动发送，请勿回复。

餐厅后厨管理系统
{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
"""
        
        return self.send_email(to_email=user.email, subject=subject, body=body)
    
    def send_batch_emails(self, notifications: List[Notification]) -> int:
        """
        批量发送通知邮件
        """
        sent_count = 0
        
        for notification in notifications:
            if self.send_notification_email(notification):
                sent_count += 1
        
        return sent_count


# 便捷函数
def send_email_notification(db: Session, notification: Notification) -> bool:
    """发送单条通知邮件"""
    email_service = EmailService(db)
    return email_service.send_notification_email(notification)


def send_pending_email_notifications(db: Session) -> int:
    """发送所有待发送的邮件通知"""
    from models.notification import Notification
    
    pending_notifications = db.query(Notification).filter(
        Notification.email_sent == False
    ).all()
    
    email_service = EmailService(db)
    sent_count = 0
    
    for notification in pending_notifications:
        if email_service.send_notification_email(notification):
            sent_count += 1
    
    return sent_count
