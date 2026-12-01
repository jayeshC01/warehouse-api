from rest_framework import serializers


class PageRequest(serializers.Serializer):
    # Capped so page * size can't overflow the database OFFSET
    page = serializers.IntegerField(min_value=0, max_value=100_000, default=0)
    size = serializers.IntegerField(min_value=1, max_value=100, default=20)
