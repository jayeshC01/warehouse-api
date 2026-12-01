from rest_framework import serializers


class PageRequest(serializers.Serializer):
    page = serializers.IntegerField(min_value=0, default=0)
    size = serializers.IntegerField(min_value=1, max_value=100, default=20)
