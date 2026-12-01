from rest_framework import serializers
from .models import *


class DeliverySerializer(serializers.ModelSerializer):
    class Meta:
        model = Delivery
        fields = ['id','contract','freelancer','description','status','submitted_at']
        read_only_fields = ['id','freelancer','status','submitted_at']