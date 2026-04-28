from datetime import datetime
from typing import List, Optional, Dict, Tuple
from sqlalchemy.orm import Session
from models.new_dish import NewDishProposal, NewDishIngredient
from models.dish import Dish, DishIngredient
from models.ingredient import Ingredient
from models.user import User
from config import Config

class NewDishService:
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
    
    def generate_proposal_number(self) -> str:
        """生成新菜提案编号"""
        today = datetime.now().strftime('%Y%m%d')
        count = self.db.query(NewDishProposal).filter(
            NewDishProposal.proposal_number.like(f'NDP{today}%')
        ).count() + 1
        return f'NDP{today}{count:04d}'
    
    def create_proposal(self, name: str, category: str, suggested_price: float,
                        prep_time: int, cook_time: int, description: str,
                        cooking_method: str, presentation: str, submitter_id: int,
                        ingredients: List[dict] = None) -> NewDishProposal:
        """
        创建新菜提案
        ingredients: [{'ingredient_id': 1, 'quantity': 0.5, 'notes': '切丝'}, ...]
        """
        # 检查是否有同名的已存在菜品
        existing_dish = self.db.query(Dish).filter(
            Dish.name == name,
            Dish.is_available == 1
        ).first()
        if existing_dish:
            raise ValueError(f"已存在同名菜品: {name}")
        
        # 检查提交者是否存在
        submitter = self.db.query(User).filter(User.id == submitter_id).first()
        if not submitter:
            raise ValueError(f"提交者不存在: {submitter_id}")
        
        proposal_number = self.generate_proposal_number()
        
        proposal = NewDishProposal(
            proposal_number=proposal_number,
            name=name,
            category=category,
            suggested_price=suggested_price,
            prep_time=prep_time,
            cook_time=cook_time,
            description=description,
            cooking_method=cooking_method,
            presentation=presentation,
            submitter_id=submitter_id,
            status='draft'
        )
        
        self.db.add(proposal)
        self.db.flush()
        
        # 添加食材
        if ingredients:
            for ing in ingredients:
                ingredient = self.db.query(Ingredient).filter(
                    Ingredient.id == ing['ingredient_id']
                ).first()
                if not ingredient:
                    raise ValueError(f"食材不存在: {ing['ingredient_id']}")
                
                new_ingredient = NewDishIngredient(
                    proposal_id=proposal.id,
                    ingredient_id=ing['ingredient_id'],
                    quantity=ing.get('quantity', 0.0),
                    notes=ing.get('notes', '')
                )
                self.db.add(new_ingredient)
        
        self.db.commit()
        self.db.refresh(proposal)
        
        return proposal
    
    def submit_proposal(self, proposal_id: int, force_submit: bool = False,
                        operator_id: int = None) -> NewDishProposal:
        """
        提交新菜提案（进入审核流程）
        
        Args:
            proposal_id: 提案ID
            force_submit: 是否强制提交（只有行政总厨可以）
            operator_id: 操作人ID（用于验证强制提交权限）
        """
        proposal = self.db.query(NewDishProposal).filter(
            NewDishProposal.id == proposal_id
        ).first()
        
        if not proposal:
            raise ValueError(f"提案不存在: {proposal_id}")
        
        if proposal.status != 'draft':
            raise ValueError(f"提案状态不允许提交: {proposal.status}")
        
        # 执行查重
        similarity_score, duplicate_details = self._check_duplicates(proposal)
        proposal.similarity_score = similarity_score
        proposal.duplicate_check_result = duplicate_details
        
        # 检查是否需要阻止提交
        if similarity_score >= Config.DISH_DUPLICATE_BLOCK_THRESHOLD:
            if not force_submit:
                raise ValueError(
                    f"查重相似度达到 {similarity_score:.0%}，超过阻止阈值 {Config.DISH_DUPLICATE_BLOCK_THRESHOLD:.0%}。"
                    f"检测到高度相似的菜品/提案：{duplicate_details}。"
                    f"如需强制提交，请联系行政总厨。"
                )
            else:
                # 强制提交需要验证用户权限
                if operator_id:
                    operator = self.db.query(User).filter(User.id == operator_id).first()
                    if not operator or operator.chef_level != 'executive':
                        raise ValueError(
                            "只有行政总厨可以强制提交高度相似的菜品提案。"
                            f"检测到相似度：{similarity_score:.0%}"
                        )
        
        # 检查警告阈值
        if similarity_score >= Config.DISH_DUPLICATE_WARNING_THRESHOLD:
            # 记录警告，但允许提交
            proposal.duplicate_check_result += " (警告：相似度较高，请审核时注意)"
        
        # 更新状态
        proposal.status = 'submitted'
        proposal.submitted_at = datetime.utcnow()
        
        self.db.commit()
        self.db.refresh(proposal)
        
        # 自动发送新菜审核通知
        self.notification_service.send_new_dish_review_notification(proposal)
        
        # 自动创建审核待办事项
        self.todo_service.create_new_dish_review_todo(proposal)
        
        return proposal
    
    def _check_duplicates(self, proposal: NewDishProposal) -> Tuple[float, str]:
        """
        检查是否有重复菜品
        返回: (相似度评分, 查重详情)
        """
        similar_dishes = []
        
        # 检查现有菜品
        existing_dishes = self.db.query(Dish).filter(
            Dish.is_available == 1
        ).all()
        
        for dish in existing_dishes:
            similarity = self._calculate_similarity(proposal, dish)
            if similarity > 0.7:  # 相似度阈值
                similar_dishes.append({
                    'dish_id': dish.id,
                    'dish_name': dish.name,
                    'similarity': similarity
                })
        
        # 检查未审核的提案
        pending_proposals = self.db.query(NewDishProposal).filter(
            NewDishProposal.status.in_(['submitted', 'reviewing']),
            NewDishProposal.id != proposal.id
        ).all()
        
        for pending in pending_proposals:
            similarity = self._calculate_proposal_similarity(proposal, pending)
            if similarity > 0.7:
                similar_dishes.append({
                    'proposal_id': pending.id,
                    'proposal_name': pending.name,
                    'similarity': similarity
                })
        
        if similar_dishes:
            max_similarity = max(d.get('similarity', 0) for d in similar_dishes)
            details = f"发现 {len(similar_dishes)} 个相似菜品/提案: "
            details += ", ".join([f"{d.get('dish_name', d.get('proposal_name'))} ({d['similarity']:.0%})" 
                                   for d in similar_dishes])
            return max_similarity, details
        
        return 0.0, "未发现相似菜品"
    
    def _calculate_similarity(self, proposal: NewDishProposal, dish: Dish) -> float:
        """
        计算新菜提案与现有菜品的相似度
        """
        similarity = 0.0
        
        # 名称相似度（简单比较）
        if proposal.name == dish.name:
            return 1.0
        if proposal.name.lower() == dish.name.lower():
            similarity += 0.4
        
        # 类别相似度
        if proposal.category == dish.category:
            similarity += 0.2
        
        # 食材相似度
        proposal_ingredients = set(ing.ingredient_id for ing in proposal.ingredients)
        dish_ingredients = set(ing.ingredient_id for ing in dish.ingredients)
        
        if proposal_ingredients and dish_ingredients:
            intersection = proposal_ingredients & dish_ingredients
            union = proposal_ingredients | dish_ingredients
            ingredient_similarity = len(intersection) / len(union) if union else 0
            similarity += ingredient_similarity * 0.4
        
        return min(similarity, 1.0)
    
    def _calculate_proposal_similarity(self, p1: NewDishProposal, p2: NewDishProposal) -> float:
        """
        计算两个新菜提案之间的相似度
        """
        similarity = 0.0
        
        if p1.name == p2.name:
            return 1.0
        if p1.name.lower() == p2.name.lower():
            similarity += 0.4
        
        if p1.category == p2.category:
            similarity += 0.2
        
        # 食材相似度
        p1_ingredients = set(ing.ingredient_id for ing in p1.ingredients)
        p2_ingredients = set(ing.ingredient_id for ing in p2.ingredients)
        
        if p1_ingredients and p2_ingredients:
            intersection = p1_ingredients & p2_ingredients
            union = p1_ingredients | p2_ingredients
            ingredient_similarity = len(intersection) / len(union) if union else 0
            similarity += ingredient_similarity * 0.4
        
        return min(similarity, 1.0)
    
    def start_review(self, proposal_id: int, reviewer_id: int) -> NewDishProposal:
        """
        开始审核
        """
        proposal = self.db.query(NewDishProposal).filter(
            NewDishProposal.id == proposal_id
        ).first()
        
        if not proposal:
            raise ValueError(f"提案不存在: {proposal_id}")
        
        # 检查审核者是否是行政总厨
        reviewer = self.db.query(User).filter(User.id == reviewer_id).first()
        if not reviewer or reviewer.chef_level != 'executive':
            raise ValueError("只有行政总厨可以审核新菜提案")
        
        if proposal.status != 'submitted':
            raise ValueError(f"提案状态不允许开始审核: {proposal.status}")
        
        proposal.status = 'reviewing'
        proposal.reviewer_id = reviewer_id
        
        self.db.commit()
        self.db.refresh(proposal)
        
        return proposal
    
    def approve_proposal(self, proposal_id: int, review_comments: str = '') -> Dish:
        """
        审核通过，添加到菜单
        """
        proposal = self.db.query(NewDishProposal).filter(
            NewDishProposal.id == proposal_id
        ).first()
        
        if not proposal:
            raise ValueError(f"提案不存在: {proposal_id}")
        
        if proposal.status != 'reviewing':
            raise ValueError(f"提案状态不允许审核通过: {proposal.status}")
        
        # 创建正式菜品
        dish = Dish(
            name=proposal.name,
            category=proposal.category,
            price=proposal.suggested_price,
            prep_time=proposal.prep_time,
            cook_time=proposal.cook_time,
            description=proposal.description,
            is_available=1
        )
        
        self.db.add(dish)
        self.db.flush()
        
        # 添加菜品配料
        for proposal_ing in proposal.ingredients:
            dish_ing = DishIngredient(
                dish_id=dish.id,
                ingredient_id=proposal_ing.ingredient_id,
                quantity=proposal_ing.quantity,
                notes=proposal_ing.notes
            )
            self.db.add(dish_ing)
        
        # 更新提案状态
        proposal.status = 'approved'
        proposal.review_comments = review_comments
        proposal.reviewed_at = datetime.utcnow()
        
        self.db.commit()
        self.db.refresh(dish)
        self.db.refresh(proposal)
        
        return dish
    
    def reject_proposal(self, proposal_id: int, review_comments: str) -> NewDishProposal:
        """
        审核拒绝
        """
        proposal = self.db.query(NewDishProposal).filter(
            NewDishProposal.id == proposal_id
        ).first()
        
        if not proposal:
            raise ValueError(f"提案不存在: {proposal_id}")
        
        if proposal.status != 'reviewing':
            raise ValueError(f"提案状态不允许拒绝: {proposal.status}")
        
        if not review_comments or len(review_comments.strip()) == 0:
            raise ValueError("拒绝时必须提供审核意见")
        
        proposal.status = 'rejected'
        proposal.review_comments = review_comments
        proposal.reviewed_at = datetime.utcnow()
        
        self.db.commit()
        self.db.refresh(proposal)
        
        return proposal
    
    def get_proposal_by_id(self, proposal_id: int) -> Optional[NewDishProposal]:
        """根据ID获取提案"""
        return self.db.query(NewDishProposal).filter(
            NewDishProposal.id == proposal_id
        ).first()
    
    def get_proposals_by_status(self, status: str) -> List[NewDishProposal]:
        """根据状态获取提案"""
        return self.db.query(NewDishProposal).filter(
            NewDishProposal.status == status
        ).order_by(NewDishProposal.created_at.desc()).all()
    
    def get_proposals_by_submitter(self, submitter_id: int) -> List[NewDishProposal]:
        """获取指定提交者的提案"""
        return self.db.query(NewDishProposal).filter(
            NewDishProposal.submitter_id == submitter_id
        ).order_by(NewDishProposal.created_at.desc()).all()
    
    def get_pending_reviews(self) -> List[NewDishProposal]:
        """获取待审核的提案"""
        return self.db.query(NewDishProposal).filter(
            NewDishProposal.status.in_(['submitted', 'reviewing'])
        ).order_by(NewDishProposal.submitted_at.asc()).all()
