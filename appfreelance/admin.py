from django.contrib import admin
from .models import *

admin.site.register(CustomUser)
admin.site.register(Project)
admin.site.register(Contract)
admin.site.register(Proposal)
admin.site.register(Review)
admin.site.register(ReviewReport)
admin.site.register(LedgerEntry)
admin.site.register(DeliveryStatusHistory)
admin.site.register(Delivery)
admin.site.register(Wallet)
admin.site.register(Invoice)
admin.site.register(Notification)