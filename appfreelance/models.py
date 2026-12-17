from django.db import models
from django.contrib.auth.models import AbstractUser
import uuid
# Create your models here.

class CustomUser(AbstractUser):
    is_client=models.BooleanField(default=False)
    is_freelancer=models.BooleanField(default=False)
    email=models.EmailField(max_length=50)
    is_email_verified=models.BooleanField(default=False)
    def __str__(self):
        return self.username

class FreelancerProfile(models.Model):
    user=models.OneToOneField(CustomUser,on_delete=models.CASCADE)
    biography=models.TextField(blank=True)
    skills=models.TextField(blank=True)
    experience=models.TextField(blank=True)
    hourly_rate=models.DecimalField(max_digits=5,decimal_places=2,null=True,blank=True)
    def __str__(self):
        return self.user.username

class PortfolioItem(models.Model):
    freelancer = models.ForeignKey(
        FreelancerProfile,
        on_delete=models.CASCADE,
        related_name='portfolio_items'
    )
    title = models.CharField(max_length=100)
    description = models.TextField()
    project_url = models.URLField(blank=True)

    def __str__(self):
        return self.title

class ClientProfile(models.Model):
    user=models.OneToOneField(CustomUser,on_delete=models.CASCADE)
    company_name=models.CharField(max_length=100,blank=True)
    organization_details=models.TextField(blank=True)
    website=models.URLField(blank=True)
    location=models.CharField(max_length=100,blank=True)
    def __str__(self):
        return self.user.username

class Project(models.Model):
    STATUS_CHOICES=[
        ('draft','Draft'),
        ('published','Published'),
        ('paused','Paused'),
        ('closed','Closed'),
        ('archived','Archived'),]
    client=models.ForeignKey(CustomUser,on_delete=models.CASCADE,related_name='projects')
    title=models.CharField(max_length=100)
    description=models.TextField()
    budget=models.DecimalField(max_digits=10,decimal_places=2)
    deadline=models.DateField()
    required_skills=models.TextField()
    status=models.CharField(choices=STATUS_CHOICES,default='draft')
    created_url=models.DateTimeField(auto_now_add=True)
    updated_url=models.DateTimeField(auto_now=True)
    def __str__(self):
        return self.title

class Proposal(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='proposals')
    freelancer = models.ForeignKey(CustomUser, on_delete=models.CASCADE)
    cover_letter = models.TextField()
    proposed_budget = models.DecimalField(max_digits=10, decimal_places=2)
    estimated_duration = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=20,choices=[
            ('pending', 'Pending'),
            ('accepted', 'Accepted'),
            ('rejected', 'Rejected'),],
        default='pending')
    def __str__(self):
        return self.project.title

class Contract(models.Model):
    proposal=models.OneToOneField(Proposal,on_delete=models.CASCADE,related_name='contract')
    status=models.CharField(max_length=20,choices=[
        ('active','Active'),
        ('completed','Completed'),
        ('cancelled','Cancelled'),],
        default='active')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.proposal.project.title

class Message(models.Model):
    contract=models.ForeignKey(Contract,on_delete=models.CASCADE,related_name='messages')
    sender=models.ForeignKey(CustomUser,on_delete=models.CASCADE)
    content=models.TextField()
    timestamp=models.DateTimeField(auto_now_add=True)
    is_read=models.BooleanField(default=False)
    def __str__(self):
        return self.sender.username


class Delivery(models.Model):
    STATUS_CHOICES=[('submitted','Submitted'),('approved','Approved'),
                    ('revision_requested','Revision Requested'),]
    contract=models.ForeignKey(Contract,on_delete=models.CASCADE,related_name='deliveries')
    freelancer=models.ForeignKey(CustomUser,on_delete=models.CASCADE,related_name='deliveries')
    description=models.TextField()
    status=models.CharField(max_length=30,choices=STATUS_CHOICES,default='submitted')
    submitted_at=models.DateTimeField(auto_now_add=True)
    def __str__(self):
        return f"Delivery - {self.contract.id}"

class DeliveryVersion(models.Model):
    delivery = models.ForeignKey(
        Delivery, on_delete=models.CASCADE, related_name='versions'
    )
    version_number = models.PositiveIntegerField()
    description = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Delivery {self.delivery.id} - Version {self.version_number}"

class DeliveryFile(models.Model):
    delivery=models.ForeignKey(Delivery,on_delete=models.CASCADE,related_name='files')
    version = models.ForeignKey(
        DeliveryVersion,on_delete=models.CASCADE,related_name='files',null=True,blank=True)
    file_name=models.CharField(max_length=200)
    object_key=models.CharField(max_length=500,unique=True)
    content_type=models.CharField(max_length=100)
    file_size=models.BigIntegerField()
    uploaded_at=models.DateTimeField(auto_now_add=True)
    def __str__(self):
        return self.file_name


class DeliveryStatusHistory(models.Model):
    delivery = models.ForeignKey(
        Delivery, on_delete=models.CASCADE, related_name='status_history'
    )
    status = models.CharField(max_length=30)
    changed_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Delivery {self.delivery.id} - {self.status}"

class Wallet(models.Model):
    user=models.OneToOneField(CustomUser,on_delete=models.CASCADE,related_name='wallet')
    available_balance=models.DecimalField(max_digits=10,decimal_places=2,default=0)
    held_balance=models.DecimalField(max_digits=10,decimal_places=2,default=0)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    def __str__(self):
        return f"{self.user.username}Wallet"

class LedgerEntry(models.Model):
    TRANSACTION_TYPES = [
        ('funding', 'Funding'),
        ('hold', 'Hold'),
        ('release', 'Release'),
        ('refund', 'Refund'),
        ('platform_fee', 'Platform Fee'),]
    wallet = models.ForeignKey(Wallet,on_delete=models.CASCADE,related_name='ledger_entries')
    contract = models.ForeignKey(
        Contract,on_delete=models.SET_NULL,null=True,blank=True,related_name='ledger_entries')
    transaction_type = models.CharField(max_length=20,choices=TRANSACTION_TYPES)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    description = models.TextField(blank=True)
    reference_id = models.UUIDField(default=uuid.uuid4,unique=True,editable=False)
    status = models.CharField(max_length=20,default='completed',
        choices=[('pending', 'Pending'),('completed', 'Completed'),('failed', 'Failed'),])
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self):
        return f"{self.wallet.user.username} - {self.transaction_type}"


class Invoice(models.Model):
    contract = models.OneToOneField(Contract,on_delete=models.PROTECT,related_name='invoice')
    invoice_number = models.CharField(max_length=50, unique=True)
    client = models.ForeignKey(CustomUser,on_delete=models.PROTECT,related_name='client_invoices')
    freelancer = models.ForeignKey(CustomUser,on_delete=models.PROTECT,related_name='freelancer_invoices')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    project = models.ForeignKey(Project,on_delete=models.PROTECT,null=True,blank=True)
    line_items = models.JSONField(default=list)
    fees = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    issued_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20,choices=[('issued', 'Issued'),('paid', 'Paid'),],default='issued')
    def __str__(self):
        return self.invoice_number

class Notification(models.Model):
    user = models.ForeignKey(CustomUser,on_delete=models.CASCADE,related_name='notifications')
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self):
        return f"{self.user.username} - Notification"

class Review(models.Model):
    contract = models.ForeignKey(Contract, on_delete=models.CASCADE, related_name='reviews')
    reviewer = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='given_reviews')
    reviewee = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='received_reviews')
    rating = models.PositiveSmallIntegerField()
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['contract', 'reviewer'],name='unique_review_per_contract_reviewer')]
    def __str__(self):
        return f"{self.reviewer.username} reviewed {self.reviewee.username}"


class ReviewReport(models.Model):
    review = models.ForeignKey(Review,on_delete=models.CASCADE,related_name='reports')
    reported_by = models.ForeignKey(CustomUser,on_delete=models.CASCADE,related_name='review_reports')
    reason = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    is_resolved = models.BooleanField(default=False)
    def __str__(self):
        return f"Report for Review {self.review.id}"