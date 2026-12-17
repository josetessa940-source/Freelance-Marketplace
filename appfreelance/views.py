from django.shortcuts import redirect
from django.http import HttpResponse
from .models import *
from .forms import *
from .serializers import *
from django.contrib import messages
from django .contrib.auth import authenticate,login,logout
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.encoding import force_bytes, force_str
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.urls import reverse
from django.conf import settings
from django.core.paginator import Paginator
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
import uuid
from .s3_storage import upload_file_to_s3
from .s3_storage import generate_presigned_download_url
import os
from decimal import Decimal, InvalidOperation,ROUND_HALF_UP
import mimetypes
from django.db.models import Q, Count, Avg, Sum
from django.db.models.functions import TruncMonth
from django.contrib.auth.decorators import login_required
from reportlab.pdfgen import canvas
from io import BytesIO
from .tasks import send_notification_email
from django.shortcuts import get_object_or_404, render
from django.http import HttpResponseForbidden
from django.db import IntegrityError, transaction
# Create your views here.

def home(request):
    return render(request,'home.html')

def register(request):
    if request.method=="POST":
        form=RegistrationForm(request.POST)
        if form.is_valid():
            user=form.save()
            uid=urlsafe_base64_encode(force_bytes(user.pk))
            token=default_token_generator.make_token(user)
            verify_url=request.build_absolute_uri(reverse('verify_email',kwargs=
            {'uidb64':uid,'token':token}))
            subject="Verify Your Email"
            message=f"""Hello{user.username},Thank you for registering.
                            Please click the link below to verify your email:{verify_url} 
                            Thank You."""
            send_mail(subject,message,settings.DEFAULT_FROM_EMAIL,[user.email],fail_silently=False)
            messages.success(request,
                             "Registration successful! Please check your email to verify your account.")
            return redirect('logn')
    else:
            form=RegistrationForm()
    return render(request,'register.html',{'form':form})

def logn(request):
    if request.method == "POST":
        username = request.POST.get('username')
        password = request.POST.get('password')

        user = authenticate(request, username=username, password=password)

        if user is not None:
            if user.is_email_verified:
                login(request, user)
                return redirect('profile')
            else:
                messages.error(request, "Please verify your email before logging in.")
        else:
            messages.error(request, "Invalid username or password.")

    return render(request, 'login.html')

def logot(request):
    logout(request)
    return redirect('home')

def forgot_password(request):
    if request.method=='POST':
        email=request.POST.get('email')
        user_model=get_user_model()
        user=user_model.objects.filter(email=email).first()
        if user:
            uid=urlsafe_base64_encode(force_bytes(user.pk))
            token=default_token_generator.make_token(user)
            reset_url=request.build_absolute_uri(reverse('reset_password',
                                                         kwargs={'uidb64':uid,'token':token}))
            subject='Password Reset Request'
            message=f"""Hello {user.username},
            You requested a password reset.
            Click the link below to reset your password:{reset_url}
            if you did not request this,ignore this email."""
            send_mail(subject,message,settings.DEFAULT_FROM_EMAIL,[user.email],fail_silently=False)
            messages.success(request,"Password reset link has been sent")
            return redirect('forgot_password')
        else:
            messages.error(request,"Invalid email address")
    return render(request,'forgot_password.html')

def reset_password(request,uidb64,token):
    user_model=get_user_model()
    try:
        uid=force_str(urlsafe_base64_decode(uidb64))
        user=user_model.objects.get(pk=uid)
    except(TypeError, ValueError, OverflowError, user_model.DoesNotExist):
        user=None
    if user is not None and default_token_generator.check_token(user,token):
        if request.method == 'POST':
            password=request.POST.get('password')
            confirm_password=request.POST.get('confirm_password')
            if password !=confirm_password:
                messages.error(request,"Passwords do not match")
            else:
                try:
                    validate_password(password,user)
                    user.set_password(password)
                    user.save()
                    messages.success(request,"Password changed successfully!")
                    return redirect('logn')
                except ValidationError as e:
                    for error in e.messages:
                        messages.error(request,error)
        return render(request,'reset_password.html')
    return render(request,'invalid_reset_link.html')

def verify_email(request,uidb64,token):
    try:
        uid=force_str(urlsafe_base64_decode(uidb64))
        user=CustomUser.objects.get(pk=uid)
    except(TypeError, ValueError, OverflowError, CustomUser.DoesNotExist):
        user=None
    if user is None:
        return HttpResponse("Invalid verification link.")
    if user.is_email_verified:
        return HttpResponse("Email already verified.")
    if default_token_generator.check_token(user,token):
        user.is_email_verified=True
        user.save()
        return HttpResponse("Email verified Successfully.")
    return HttpResponse("Invalid or expired verification link.")



def profile(request):
    if not request.user.is_authenticated:
        return redirect('logn')

    user_form = UserProfileForm(instance=request.user)
    freelancer_form = None
    client_form = None
    freelancer = None
    client = None

    if request.user.is_freelancer:
        freelancer, created = FreelancerProfile.objects.get_or_create(
            user=request.user
        )
        freelancer_form = FreelancerProfileForm(instance=freelancer)

    if request.user.is_client:
        client, created = ClientProfile.objects.get_or_create(
            user=request.user
        )
        client_form = ClientProfileForm(instance=client)

    if request.method == "POST":
        user_form = UserProfileForm(
            request.POST, instance=request.user
        )

        if request.user.is_freelancer:
            freelancer_form = FreelancerProfileForm(
                request.POST, instance=freelancer
            )

        if request.user.is_client:
            client_form = ClientProfileForm(
                request.POST, instance=client
            )

        if user_form.is_valid():
            if freelancer_form is None or freelancer_form.is_valid():
                if client_form is None or client_form.is_valid():

                    user_form.save()

                    if freelancer_form:
                        freelancer_form.save()

                    if client_form:
                        client_form.save()

                    messages.success(
                        request, "Profile updated successfully!"
                    )
                    return redirect('profile')

    # Freelancer Dashboard Analytics
    analytics = {}

    if request.user.is_freelancer:

        # Total proposals
        total_proposals = Proposal.objects.filter(
            freelancer=request.user
        ).count()

        # Accepted proposals
        accepted_proposals = Proposal.objects.filter(
            freelancer=request.user,
            status='accepted'
        ).count()

        # Acceptance rate
        if total_proposals > 0:
            acceptance_rate = (
                accepted_proposals / total_proposals
            ) * 100
        else:
            acceptance_rate = 0

        # Active contracts
        active_projects = Contract.objects.filter(
            proposal__freelancer=request.user,
            status='active'
        ).count()

        # Completed contracts
        completed_projects = Contract.objects.filter(
            proposal__freelancer=request.user,
            status='completed'
        ).count()

        # Released earnings (net freelancer payment)
        released_earnings = LedgerEntry.objects.filter(
            wallet__user=request.user,
            transaction_type='release',
            status='completed'
        ).aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0.00')

        # Held earnings from active contracts
        held_earnings = LedgerEntry.objects.filter(
            transaction_type='hold',
            status='completed',
            contract__proposal__freelancer=request.user,
            contract__status='active'
        ).aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0.00')

        # Review count
        review_count = Review.objects.filter(
            reviewee=request.user
        ).count()

        # Average rating
        average_rating = Review.objects.filter(
            reviewee=request.user
        ).aggregate(
            average=Avg('rating')
        )['average'] or 0

        # Monthly earnings trend
        monthly_trends = LedgerEntry.objects.filter(
            wallet__user=request.user,
            transaction_type='release',
            status='completed'
        ).annotate(
            month=TruncMonth('created_at')
        ).values(
            'month'
        ).annotate(
            earnings=Sum('amount')
        ).order_by('month')

        analytics = {
            'total_proposals': total_proposals,
            'accepted_proposals': accepted_proposals,
            'acceptance_rate': round(acceptance_rate, 2),
            'active_projects': active_projects,
            'completed_projects': completed_projects,
            'released_earnings': released_earnings,
            'held_earnings': held_earnings,
            'review_count': review_count,
            'average_rating': round(average_rating, 2),
            'monthly_trends': monthly_trends,
        }

    return render(request, 'profile.html', {
        'user_form': user_form,
        'freelancer_form': freelancer_form,
        'client_form': client_form,
        'analytics': analytics
    })


def admin_analytics_login(request):

    if request.method == "POST":
        username = request.POST.get('username')
        password = request.POST.get('password')

        print("USERNAME:", username)
        print("PASSWORD RECEIVED:", bool(password))

        user = authenticate(request, username=username, password=password)

        print("AUTHENTICATED USER:", user)

        if user is not None and user.is_superuser:
            login(request, user)
            request.session['admin_analytics_verified'] = True
            return redirect('admin_analytics')
        else:
            messages.error(request, "Invalid admin username or password.")

    return render(request, 'admin_analytics_login.html')

def admin_analytics(request):
    if not request.user.is_authenticated or not request.user.is_superuser:
        return redirect('admin_analytics_login')

    if not request.session.get('admin_analytics_verified'):
        return redirect('admin_analytics_login')

    analytics = {
        'total_users': CustomUser.objects.count(),
        'total_clients': CustomUser.objects.filter(is_client=True).count(),
        'total_freelancers': CustomUser.objects.filter(is_freelancer=True).count(),

        'total_projects': Project.objects.count(),
        'published_projects': Project.objects.filter(status='published').count(),

        'total_proposals': Proposal.objects.count(),
        'accepted_proposals': Proposal.objects.filter(status='accepted').count(),

        'total_contracts': Contract.objects.count(),
        'active_contracts': Contract.objects.filter(status='active').count(),
        'completed_contracts': Contract.objects.filter(status='completed').count(),

        'total_reviews': Review.objects.count(),
        'total_reports': ReviewReport.objects.count(),
        'pending_reports': ReviewReport.objects.filter(is_resolved=False).count(),

        'total_transactions': LedgerEntry.objects.count(),
        'total_released_amount': LedgerEntry.objects.filter(
            transaction_type='release',
            status='completed'
        ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00'),

        'total_held_amount': Wallet.objects.aggregate(
            total=Sum('held_balance')
        )['total'] or Decimal('0.00'),
    }

    audit_records = LedgerEntry.objects.select_related(
        'wallet__user', 'contract'
    ).order_by('-created_at')[:50]

    delivery_records = DeliveryStatusHistory.objects.select_related(
        'delivery'
    ).order_by('-changed_at')[:50]

    review_reports = ReviewReport.objects.select_related(
        'review', 'reported_by'
    ).order_by('-created_at')[:50]

    return render(request, 'admin_analytics.html', {
        'analytics': analytics,
        'audit_records': audit_records,
        'delivery_records': delivery_records,
        'review_reports': review_reports,
    })



def freelancer_profile(request):
    if not request.user.is_authenticated:
        return redirect('logn')

    if not request.user.is_freelancer:
        return redirect('profile')

    freelancer, created = FreelancerProfile.objects.get_or_create(
        user=request.user)

    if request.method == "POST":
        form = FreelancerProfileForm(request.POST, instance=freelancer)
        if form.is_valid():
            form.save()
            messages.success(request, "Freelancer profile updated successfully!")
            return redirect('freelancer_profile')
    else:
        form = FreelancerProfileForm(instance=freelancer)

    return render(request, 'freelancer_profile.html', {'form': form})

def portfolio(request):
    if not request.user.is_authenticated:
        return redirect('logn')

    if not request.user.is_freelancer:
        return redirect('profile')

    freelancer = get_object_or_404(
        FreelancerProfile, user=request.user
    )

    if request.method == "POST":
        form = PortfolioItemForm(request.POST)
        if form.is_valid():
            portfolio = form.save(commit=False)
            portfolio.freelancer = freelancer
            portfolio.save()
            messages.success(request, "Portfolio added successfully!")
            return redirect('profile')
    else:
        form = PortfolioItemForm()

    return render(request, 'portfolio.html', {'form': form})

def view_portfolio(request):
    if not request.user.is_authenticated:
        return redirect('logn')

    if not request.user.is_freelancer:
        return redirect('profile')

    freelancer = get_object_or_404(
        FreelancerProfile, user=request.user
    )

    portfolios = PortfolioItem.objects.filter(freelancer=freelancer)

    return render(request, 'view_portfolio.html', {
        'portfolios': portfolios
    })

def edit_portfolio(request, id):
    if not request.user.is_authenticated:
        return redirect('logn')

    if not request.user.is_freelancer:
        return redirect('profile')

    portfolio = get_object_or_404(
        PortfolioItem,
        id=id,
        freelancer__user=request.user
    )

    if request.method == "POST":
        form = PortfolioItemForm(request.POST, instance=portfolio)

        if form.is_valid():
            form.save()
            messages.success(request, "Portfolio updated successfully!")
            return redirect('view_portfolio')
    else:
        form = PortfolioItemForm(instance=portfolio)

    return render(request, 'edit_portfolio.html', {'form': form})

def delete_portfolio(request, id):
    if not request.user.is_authenticated:
        return redirect('logn')

    if not request.user.is_freelancer:
        return redirect('profile')

    portfolio = get_object_or_404(
        PortfolioItem,
        id=id,
        freelancer__user=request.user
    )

    if request.method == "POST":
        portfolio.delete()
        messages.success(request, "Portfolio deleted successfully!")
        return redirect('view_portfolio')

    return render(request, 'delete_portfolio.html', {
        'portfolio': portfolio
    })

def create_project(request):
    if not request.user.is_authenticated:
        return redirect('logn')
    if not request.user.is_client:
        return redirect('profile')
    if request.method=='POST':
        form = ProjectForm(request.POST)
        if form.is_valid():
            project=form.save(commit=False)
            project.client=request.user
            project.save()
            messages.success(request,"Project created successfully!")
            return redirect('profile')
    else:
        form=ProjectForm()
    return render(request,'project_form.html',{'form':form})

def my_projects(request):
    if not request.user.is_authenticated:
        return redirect('logn')

    if not request.user.is_client:
        return redirect('profile')

    status = request.GET.get('status')

    projects = Project.objects.filter(client=request.user)

    if status:
        projects = projects.filter(status=status)

    return render(request, 'my_projects.html', {'projects': projects})

def edit_project(request, id):
    if not request.user.is_authenticated:
        return redirect('logn')

    project = get_object_or_404(Project, id=id)

    if project.client != request.user and not request.user.is_staff:
        return redirect('profile')

    if request.method == "POST":
        form = ProjectForm(request.POST, instance=project)
        if form.is_valid():
            form.save()
            messages.success(request, "Project updated successfully!")
            return redirect('profile')
    else:
        form = ProjectForm(instance=project)

    return render(request, 'project_form.html', {'form': form})
def publish_project(request, id):
    if not request.user.is_authenticated:
        return redirect('logn')
    if not request.user.is_client:
        return redirect('profile')
    project = get_object_or_404(Project, id=id, client=request.user)
    if request.method == "POST" and project.status == 'draft':
        project.status='published'
        project.save()
        messages.success(request,"Project published successfully!")
    return redirect('my_projects')

def pause_project(request, id):
    if not request.user.is_authenticated:
        return redirect('logn')

    if not request.user.is_client:
        return redirect('profile')

    project = get_object_or_404(Project, id=id, client=request.user)

    if request.method == "POST" and project.status == 'published':
        project.status = 'paused'
        project.save()
        messages.success(request, "Project paused successfully!")

    return redirect('my_projects')

def close_project(request, id):
    if not request.user.is_authenticated:
        return redirect('logn')

    if not request.user.is_client:
        return redirect('profile')

    project = get_object_or_404(Project, id=id, client=request.user)

    if request.method == "POST" and project.status in ['published', 'paused']:
        project.status = 'closed'
        project.save()
        messages.success(request, "Project closed successfully!")

    return redirect('my_projects')

def archive_project(request, id):
    if not request.user.is_authenticated:
        return redirect('logn')

    if not request.user.is_client:
        return redirect('profile')

    project = get_object_or_404(Project, id=id, client=request.user)

    if request.method == "POST" and project.status == 'closed':
        project.status = 'archived'
        project.save()
        messages.success(request, "Project archived successfully!")

    return redirect('my_projects')

def browse_projects(request):
    projects=Project.objects.filter(status='published').order_by('-id')
    return render(request,'browse_projects.html',{'projects':projects})

def browse_projects(request):
    search = request.GET.get('search')

    projects = Project.objects.filter(status='published').order_by('-id')

    if search:
        projects = projects.filter(
            title__icontains=search
        ) | projects.filter(
            description__icontains=search
        ) | projects.filter(
            required_skills__icontains=search
        )

    return render(request, 'browse_projects.html', {'projects': projects })

def browse_projects(request):
    search = request.GET.get('search')
    min_budget = request.GET.get('min_budget')
    max_budget = request.GET.get('max_budget')
    sort_by = request.GET.get('sort_by')

    projects = Project.objects.filter(status='published').order_by('-id')

    if search:
        projects = projects.filter(
            title__icontains=search
        ) | projects.filter(
            description__icontains=search
        ) | projects.filter(
            required_skills__icontains=search
        )

    if min_budget:
        projects = projects.filter(budget__gte=min_budget)

    if max_budget:
        projects = projects.filter(budget__lte=max_budget)

    if sort_by == 'budget_low':
        projects = projects.order_by('budget')

    elif sort_by == 'budget_high':
        projects = projects.order_by('-budget')

    elif sort_by == 'newest':
        projects = projects.order_by('-id')

    elif sort_by == 'oldest':
        projects = projects.order_by('id')
    paginator = Paginator(projects, 5)
    page_number = request.GET.get('page')
    projects = paginator.get_page(page_number)

    return render(request, 'browse_projects.html', {'projects': projects})

def submit_proposal(request, id):
    if not request.user.is_authenticated:
        return redirect('logn')

    if not request.user.is_freelancer:
        return redirect('profile')

    project = get_object_or_404(Project, id=id)
    if Proposal.objects.filter(project=project,freelancer=request.user,status='pending').exists():
        messages.error(request, "You have already submitted a proposal for this project.")
        return redirect('browse_projects')
    if project.status != 'published':
        messages.error(request, "This project is not accepting proposals.")
        return redirect('browse_projects')

    if request.method == "POST":
        form = ProposalForm(request.POST)
        if form.is_valid():
            proposal = form.save(commit=False)
            proposal.project = project
            proposal.freelancer = request.user
            proposal.save()
            messages.success(request, "Proposal submitted successfully!")
            return redirect('browse_projects')
    else:
        form = ProposalForm()

    return render(request, 'proposal_form.html', {'form': form,'project': project})

def view_proposals(request, id):
    if not request.user.is_authenticated:
        return redirect('logn')

    if not request.user.is_client:
        return redirect('profile')

    project = get_object_or_404(Project, id=id, client=request.user)

    proposals = Proposal.objects.filter(project=project)

    return render(request,
                  'view_proposals.html', {'project': project,'proposals': proposals})

def accept_proposal(request, id):
    if not request.user.is_authenticated or not request.user.is_client:
        return redirect('profile')

    with transaction.atomic():
        proposal = get_object_or_404(
            Proposal.objects.select_for_update(),
            id=id,project__client=request.user)

        if request.method == "POST" and proposal.status == 'pending':

            already_accepted = Proposal.objects.filter(
                project=proposal.project,
                status='accepted').exists()

            if already_accepted:
                messages.error(request, "Another proposal has already been accepted.")
            else:
                proposal.status = 'accepted'
                proposal.decided_at = timezone.now()
                proposal.save()
                print("DECIDED AT:", proposal.decided_at)
                Contract.objects.create(proposal=proposal,status='active')
                messages.success(request, "Proposal accepted and contract created successfully!")
        return redirect('view_proposals', id=proposal.project.id)

def reject_proposal(request, id):
    if not request.user.is_authenticated or not request.user.is_client:
        return redirect('profile')

    proposal = get_object_or_404(Proposal,id=id,project__client=request.user)

    if request.method == "POST" and proposal.status == 'pending':
        proposal.status = 'rejected'
        proposal.decided_at = timezone.now()
        proposal.save()
        messages.success(request, "Proposal rejected successfully!")

    return redirect('view_proposals', id=proposal.project.id)

def complete_contract(request, id):
    if not request.user.is_authenticated:
        return redirect('logn')

    contract = get_object_or_404(Contract, id=id)

    if request.method == "POST":
        if request.user not in [
            contract.proposal.project.client,
            contract.proposal.freelancer]:
            return redirect('profile')

        if contract.status == 'active':
            contract.status = 'completed'
            contract.completed_at = timezone.now()
            contract.save()
            messages.success(request, "Contract completed successfully!")

    return redirect('profile')


def cancel_contract(request, id):
    if not request.user.is_authenticated:
        return redirect('logn')

    if request.method != "POST":
        return redirect('my_contracts')

    with transaction.atomic():
        contract = get_object_or_404(
            Contract.objects.select_for_update().select_related(
                'proposal__project__client',
                'proposal__freelancer'
            ),
            id=id
        )

        client = contract.proposal.project.client
        freelancer = contract.proposal.freelancer

        if request.user not in [client, freelancer]:
            return redirect('profile')

        if contract.status != 'active':
            messages.error(request, "Contract cannot be cancelled.")
            return redirect('my_contracts')

        client_wallet = Wallet.objects.select_for_update().get(
            user=client
        )

        hold_entry = LedgerEntry.objects.filter(
            contract=contract,
            wallet=client_wallet,
            transaction_type='hold'
        ).first()

        if hold_entry:
            if LedgerEntry.objects.filter(
                contract=contract,
                transaction_type='release'
            ).exists():
                messages.error(
                    request, "Payment has already been released."
                )
                return redirect('my_contracts')

            if LedgerEntry.objects.filter(
                contract=contract,
                transaction_type='refund'
            ).exists():
                messages.error(
                    request, "Contract amount already refunded."
                )
                return redirect('my_contracts')

            amount = hold_entry.amount

            if client_wallet.held_balance < amount:
                messages.error(request, "Insufficient held balance.")
                return redirect('my_contracts')

            client_wallet.held_balance -= amount
            client_wallet.available_balance += amount
            client_wallet.save()

            LedgerEntry.objects.create(
                wallet=client_wallet,
                contract=contract,
                transaction_type='refund',
                amount=amount,
                description='Contract cancellation refund'
            )

        contract.status = 'cancelled'
        contract.cancelled_at = timezone.now()
        contract.save()

    messages.success(request, "Contract cancelled and refund processed!")
    return redirect('my_contracts')

def my_contracts(request):
    if not request.user.is_authenticated:
        return redirect('logn')

    if request.user.is_staff:
        contracts = Contract.objects.all()
    else:
        contracts = Contract.objects.filter(
            models.Q(proposal__project__client=request.user) |
            models.Q(proposal__freelancer=request.user))
    return render(request, 'my_contracts.html', {'contracts': contracts})

def chat_room(request,contract_id):
    if not request.user.is_authenticated:
        return redirect('logn')
    contract=get_object_or_404(Contract,id=contract_id)
    if request.user not in[contract.proposal.project.client,
                           contract.proposal.freelancer]:
        return redirect('profile')
    return render(request,'chat_room.html',{'contract':contract})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def submit_delivery(request):
    if not request.user.is_freelancer:
        return Response(
            {'error': 'Only freelancers can submit deliveries.'},status=status.HTTP_403_FORBIDDEN)

    serializer = DeliverySerializer(data=request.data)
    delivery_id = request.data.get('delivery_id')

    if serializer.is_valid():
        contract = serializer.validated_data['contract']

        if contract.proposal.freelancer != request.user:
            return Response(
                {'error': 'You are not authorized for this contract.'},
                status=status.HTTP_403_FORBIDDEN)

        if contract.status != 'active':
            return Response(
                {'error': 'Contract is not active.'},status=status.HTTP_400_BAD_REQUEST)

        files = request.FILES.getlist('files')

        MAX_FILE_SIZE = 10 * 1024 * 1024

        ALLOWED_EXTENSIONS = ['.pdf', '.doc', '.docx','.jpg', '.jpeg', '.png']

        for file in files:
            if not file.name or '..' in file.name:
                return Response({'error': 'Invalid file name.'},status=status.HTTP_400_BAD_REQUEST)

            if file.size > MAX_FILE_SIZE:
                return Response(
                    {'error': 'File size exceeds the limit.'},status=status.HTTP_400_BAD_REQUEST)

            ext = os.path.splitext(file.name)[1].lower()

            if ext not in ALLOWED_EXTENSIONS:
                return Response(
                    {'error': f'{file.name} is not an allowed file type.'},
                    status=status.HTTP_400_BAD_REQUEST)

        if delivery_id:
            try:
                delivery = Delivery.objects.get(id=delivery_id,freelancer=request.user)
            except Delivery.DoesNotExist:
                return Response(
                    {'error': 'Delivery not found.'},status=status.HTTP_404_NOT_FOUND)

            if delivery.status != 'revision_requested':
                return Response(
                    {'error': 'Only revision-requested deliveries can be resubmitted.'},
                    status=status.HTTP_400_BAD_REQUEST)

            if delivery.contract != contract:
                return Response(
                    {'error': 'Contract mismatch.'},status=status.HTTP_400_BAD_REQUEST)

            last_version = delivery.versions.order_by('-version_number').first()

            if last_version:
                next_version = last_version.version_number + 1
            else:
                next_version = 1

            delivery.description = serializer.validated_data['description']

        else:
            delivery = serializer.save(freelancer=request.user)
            next_version = 1

        version = DeliveryVersion.objects.create(
            delivery=delivery,version_number=next_version,description=delivery.description)
        # DeliveryStatusHistory.objects.create(
        #     delivery=delivery,
        #     status='submitted'
        # )

        try:
            for file in files:
                object_key = f"deliveries/{delivery.id}/{uuid.uuid4().hex}"

                if not object_key.startswith(f"deliveries/{delivery.id}/"):
                    return Response(
                        {'error': 'Invalid object key.'},status=status.HTTP_400_BAD_REQUEST)

                upload_file_to_s3(file, object_key)

                DeliveryFile.objects.create(
                    delivery=delivery,version=version,file_name=file.name,object_key=object_key,
                    content_type=file.content_type or 'application/octet-stream',file_size=file.size)
        except Exception as e:
            return Response(
                {'error': f'File upload failed: {str(e)}'},status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        delivery.status = 'submitted'
        delivery.save(update_fields=['description', 'status'])
        DeliveryStatusHistory.objects.create(delivery=delivery, status='submitted')

        return Response({'message': 'Delivery submitted successfully.','delivery_id': delivery.id,
            'version': next_version,'status': delivery.status}, status=status.HTTP_201_CREATED)

    return Response(serializer.errors,status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def download_delivery_file(request, file_id):

    try:
        delivery_file = DeliveryFile.objects.select_related(
            'delivery__contract__proposal__project'
        ).get(id=file_id)

    except DeliveryFile.DoesNotExist:
        return Response(
            {'error': 'File not found.'},
            status=status.HTTP_404_NOT_FOUND
        )

    delivery = delivery_file.delivery
    client = delivery.contract.proposal.project.client

    if request.user != delivery.freelancer and request.user != client:
        return Response(
            {'error': 'You are not authorized to download this file.'},
            status=status.HTTP_403_FORBIDDEN)

    url = generate_presigned_download_url( delivery_file.object_key)

    return Response({'download_url': url})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def review_delivery(request, delivery_id):

    if not request.user.is_client:
        return Response(
            {'error': 'Only clients can review deliveries.'},
            status=status.HTTP_403_FORBIDDEN
        )

    action = request.data.get('action')

    if action not in ['approve', 'revision']:
        return Response(
            {'error': 'Invalid action. Use approve or revision.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    with transaction.atomic():

        try:
            delivery = Delivery.objects.select_for_update().select_related(
                'contract__proposal__project',
                'contract__proposal__freelancer'
            ).get(id=delivery_id)

        except Delivery.DoesNotExist:
            return Response(
                {'error': 'Delivery not found.'},
                status=status.HTTP_404_NOT_FOUND
            )

        client = delivery.contract.proposal.project.client
        freelancer = delivery.contract.proposal.freelancer
        contract = delivery.contract

        if request.user != client:
            return Response(
                {'error': 'You are not authorized to review this delivery.'},
                status=status.HTTP_403_FORBIDDEN
            )

        if delivery.status != 'submitted':
            return Response(
                {'error': 'Only submitted deliveries can be reviewed.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if action == 'revision':
            delivery.status = 'revision_requested'
            delivery.save(update_fields=['status'])

            DeliveryStatusHistory.objects.create(
                delivery=delivery,
                status='revision_requested'
            )

            return Response({
                'message': 'Revision requested successfully.',
                'delivery_id': delivery.id,
                'status': delivery.status
            }, status=status.HTTP_200_OK)

        # Lock both wallets in consistent ID order
        wallets = Wallet.objects.select_for_update().filter(
            user__in=[client, freelancer]
        ).order_by('id')

        wallet_map = {
            wallet.user_id: wallet for wallet in wallets
        }

        client_wallet = wallet_map.get(client.id)
        freelancer_wallet = wallet_map.get(freelancer.id)

        if not client_wallet or not freelancer_wallet:
            return Response(
                {'error': 'Wallet not found.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        hold_entry = LedgerEntry.objects.filter(
            contract=contract,
            transaction_type='hold',
            wallet=client_wallet
        ).first()

        if not hold_entry:
            return Response(
                {'error': 'Contract has not been funded.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if LedgerEntry.objects.filter(
            contract=contract,
            transaction_type='release',
            wallet=client_wallet
        ).exists():
            return Response(
                {'error': 'Payment has already been released.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        amount = hold_entry.amount

        if client_wallet.held_balance < amount:
            return Response(
                {'error': 'Insufficient held balance.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        platform_fee = (amount * Decimal('0.10')).quantize(
            Decimal('0.01'),
            rounding=ROUND_HALF_UP
        )

        freelancer_amount = amount - platform_fee

        client_wallet.held_balance -= amount
        client_wallet.save(update_fields=['held_balance'])

        freelancer_wallet.available_balance += freelancer_amount
        freelancer_wallet.save(update_fields=['available_balance'])

        LedgerEntry.objects.create(
            wallet=client_wallet,
            contract=contract,
            transaction_type='release',
            amount=amount,
            description='Payment released from held balance'
        )

        LedgerEntry.objects.create(
            wallet=freelancer_wallet,
            contract=contract,
            transaction_type='release',
            amount=freelancer_amount,
            description='Payment received after 10% platform fee'
        )

        LedgerEntry.objects.create(
            wallet=freelancer_wallet,
            contract=contract,
            transaction_type='platform_fee',
            amount=platform_fee,
            description='10% platform fee deducted')

        delivery.status = 'approved'
        delivery.save(update_fields=['status'])
        Invoice.objects.get_or_create(
            contract=contract,defaults={
                'invoice_number': f'INV-{contract.id:06d}','client': client,
                'freelancer': freelancer,'project': contract.proposal.project,'line_items': [
                    {
                        'description': contract.proposal.project.title,'amount': str(amount)}],
                'amount': amount,'fees': platform_fee,'tax': Decimal('0.00'),'status': 'paid'})

        DeliveryStatusHistory.objects.create(
            delivery=delivery,
            status='approved'
        )
        # Create in-app notification for freelancer
        Notification.objects.create(
            user=freelancer,
            message=(
                f"Your payment for the project "
                f"'{contract.proposal.project.title}' "
                f"has been released successfully."
            )
        )
        transaction.on_commit(
            lambda: send_notification_email.delay(
                "Payment Released Successfully",
                f"Your payment for the project '{contract.proposal.project.title}' has been released successfully.",
                freelancer.email
            )
        )

    return Response({
        'message': 'Delivery approved and payment released successfully.',
        'delivery_id': delivery.id,
        'status': delivery.status,
        'contract_amount': str(amount),
        'platform_fee': str(platform_fee),
        'freelancer_amount': str(freelancer_amount)
    }, status=status.HTTP_200_OK)



def wallet_view(request):
    if not request.user.is_authenticated:
        return redirect('logn')

    wallet, created = Wallet.objects.get_or_create(user=request.user)

    if request.method == 'POST':

        if not request.user.is_client:
            messages.error(request, "Only clients can add funds.")
            return redirect('wallet')

        try:
            amount = Decimal(request.POST.get('amount', '0'))

            if amount <= 0 or amount.as_tuple().exponent < -2:
                messages.error(request, "Enter a valid amount.")
                return redirect('wallet')

            if amount > Decimal('9999999999.99'):
                messages.error(request, "Amount is too large.")
                return redirect('wallet')

            with transaction.atomic():
                wallet = Wallet.objects.select_for_update().get(
                    user=request.user)

                wallet.available_balance += amount
                wallet.save()

                LedgerEntry.objects.create(
                    wallet=wallet,
                    transaction_type='funding',
                    amount=amount,
                    description='Wallet funded successfully')

            messages.success(request, "Funds added successfully.")

        except (InvalidOperation, ValueError):
            messages.error(request, "Enter a valid amount.")

        return redirect('wallet')

    transactions = LedgerEntry.objects.filter(
        wallet=wallet).order_by('-created_at')

    return render(request, 'wallet.html', {'wallet': wallet,'transactions': transactions})

def fund_contract(request, id):
    if not request.user.is_authenticated:
        return redirect('logn')

    if request.method != 'POST':
        return redirect('my_contracts')

    contract = get_object_or_404(
        Contract.objects.select_related('proposal__project', 'proposal__freelancer'),
        id=id
    )

    if request.user != contract.proposal.project.client:
        messages.error(request, "You are not authorized.")
        return redirect('my_contracts')

    if contract.status != 'active':
        messages.error(request, "Contract is not active.")
        return redirect('my_contracts')

    with transaction.atomic():
        wallet = Wallet.objects.select_for_update().get(
            user=request.user)

        if LedgerEntry.objects.filter(
            contract=contract,
            transaction_type='hold').exists():
            messages.error(request, "Contract is already funded.")

        else:
            amount = contract.proposal.proposed_budget

            if amount <= 0:
                messages.error(request, "Invalid contract amount.")

            elif wallet.available_balance < amount:
                messages.error(request, "Insufficient wallet balance.")

            else:
                wallet.available_balance -= amount
                wallet.held_balance += amount
                wallet.save()

                LedgerEntry.objects.create(
                    wallet=wallet,
                    contract=contract,
                    transaction_type='hold',
                    amount=amount,
                    description='Funds held for contract')

                messages.success(request, "Contract funded successfully!")

    return redirect('my_contracts')


@login_required
def my_invoices(request):
    invoices = Invoice.objects.filter(
        Q(client=request.user) |
        Q(freelancer=request.user)).select_related('contract', 'project')

    return render(request, 'my_invoices.html', {'invoices': invoices})


@login_required
def download_invoice(request, invoice_id):
    invoice = get_object_or_404(
        Invoice.objects.filter(
            Q(client=request.user) | Q(freelancer=request.user)
        ),
        id=invoice_id
    )

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)

    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(180, 800, "INVOICE")

    pdf.setFont("Helvetica", 12)
    pdf.drawString(50, 750, f"Invoice Number: {invoice.invoice_number}")
    pdf.drawString(50, 720, f"Project: {invoice.project.title if invoice.project else 'N/A'}")
    pdf.drawString(50, 690, f"Client: {invoice.client.username}")
    pdf.drawString(50, 660, f"Freelancer: {invoice.freelancer.username}")
    pdf.drawString(50, 630, f"Amount: Rs. {invoice.amount}")
    pdf.drawString(50, 600, f"Fees: Rs. {invoice.fees}")
    pdf.drawString(50, 570, f"Tax: Rs. {invoice.tax}")
    pdf.drawString(50, 540, f"Status: {invoice.status}")
    pdf.drawString(50, 510, f"Issue Date: {invoice.issued_at}")

    pdf.save()

    buffer.seek(0)

    response = HttpResponse(buffer, content_type='application/pdf')
    response['Content-Disposition'] = (
        f'attachment; filename="{invoice.invoice_number}.pdf"'
    )

    return response

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def notification_list(request):
    notifications = Notification.objects.filter(
        user=request.user
    ).order_by('-created_at')

    serializer = NotificationSerializer(notifications, many=True)
    return Response(serializer.data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def mark_notification_read(request, notification_id):
    notification = get_object_or_404(
        Notification,
        id=notification_id,
        user=request.user
    )

    notification.is_read = True
    notification.save()

    return Response({
        'message': 'Notification marked as read successfully.',
        'notification_id': notification.id,
        'is_read': notification.is_read
    })

@login_required
def notifications_page(request):
    notifications = Notification.objects.filter(
        user=request.user
    ).order_by('-created_at')

    return render(request, 'notifications.html', {
        'notifications': notifications
    })


@login_required
def mark_notification_read_page(request, notification_id):
    notification = get_object_or_404(
        Notification,
        id=notification_id,
        user=request.user
    )

    notification.is_read = True
    notification.save()

    return redirect('notifications_page')


@login_required
def submit_review(request, contract_id):

    contract = get_object_or_404(Contract, id=contract_id)

    if contract.status != 'completed':
        messages.error(request, "Reviews are allowed only after contract completion.")
        return redirect('my_contracts')

    if request.method == 'POST':
        rating = request.POST.get('rating')
        comment = request.POST.get('comment', '')

        if request.user == contract.proposal.project.client:
            reviewee = contract.proposal.freelancer

        elif request.user == contract.proposal.freelancer:
            reviewee = contract.proposal.project.client

        else:
            messages.error(request, "You are not part of this contract.")
            return redirect('my_contracts')

        if Review.objects.filter(
            contract=contract,
            reviewer=request.user
        ).exists():
            messages.error(request, "You have already reviewed this user.")
            return redirect('my_contracts')

        try:
            rating = int(rating)
        except (TypeError, ValueError):
            messages.error(request, "Please provide a valid rating.")
            return redirect('my_contracts')

        if rating < 1 or rating > 5:
            messages.error(request, "Rating must be between 1 and 5.")
            return redirect('my_contracts')

        try:
            with transaction.atomic():
                Review.objects.create(
                    contract=contract,
                    reviewer=request.user,
                    reviewee=reviewee,
                    rating=rating,
                    comment=comment
                )

        except IntegrityError:
            messages.error(request, "You have already reviewed this user.")
            return redirect('my_contracts')

        messages.success(request, "Review submitted successfully!")
        return redirect('my_contracts')

    return redirect('my_contracts')

@login_required
def view_reviews(request, contract_id):

    contract = get_object_or_404(Contract, id=contract_id)

    if request.user not in [
        contract.proposal.project.client,
        contract.proposal.freelancer]:
        return HttpResponseForbidden("You are not allowed to view these reviews.")

    if request.user == contract.proposal.project.client:
        reviews = Review.objects.filter(
            contract=contract,
            reviewer=contract.proposal.freelancer,
            reviewee=request.user)
    else:
        reviews = Review.objects.filter(
            contract=contract,
            reviewer=contract.proposal.project.client,
            reviewee=request.user)
    reviews = reviews.select_related('reviewer', 'reviewee').order_by('-created_at')

    return render(request, 'view_reviews.html', {'contract': contract,'reviews': reviews})



@login_required
def report_review(request, review_id):

    review = get_object_or_404(Review, id=review_id)

    if request.method == 'POST':
        reason = request.POST.get('reason', '').strip()

        if not reason:
            messages.error(request, "Please provide a reason.")
            return redirect('view_reviews', contract_id=review.contract.id)

        if review.reviewer == request.user:
            messages.error(request, "You cannot report your own review.")
            return redirect('view_reviews', contract_id=review.contract.id)

        ReviewReport.objects.create(
            review=review,
            reported_by=request.user,
            reason=reason
        )

        messages.success(request, "Review reported successfully!")

    return redirect('view_reviews', contract_id=review.contract.id)