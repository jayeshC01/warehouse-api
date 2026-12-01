from rest_framework import serializers

from warehouse.model.constants.warehouse_constants import PalletStatus
from warehouse.model.request.page_request import PageRequest


class LoadPalletRequest(serializers.Serializer):
    palletNumber = serializers.RegexField(
        r"^[A-Za-z0-9-]+$", max_length=30, error_messages={"invalid": "Use letters, digits or '-' only."}
    )
    barcode = serializers.RegexField(
        r"^[A-Za-z0-9]+$", min_length=4, max_length=64, error_messages={"invalid": "Use letters and digits only."}
    )
    productName = serializers.RegexField(
        r"^[^\x00-\x1f\x7f]+$", max_length=200, error_messages={"invalid": "Must be a single line of text."}
    )
    quantity = serializers.IntegerField(min_value=1, max_value=100000)

    # Stored in upper case so "p-100" and "P-100" are the same pallet
    def validate_palletNumber(self, value):
        return value.upper()

    def validate_barcode(self, value):
        return value.upper()


class UnloadPalletRequest(serializers.Serializer):
    # The pallet the user saw on the map, so a stale screen can't unload a different pallet
    palletId = serializers.CharField(max_length=36)


class PalletSearchRequest(PageRequest):
    status = serializers.ChoiceField(choices=PalletStatus.choices, required=False)
    search = serializers.CharField(max_length=100, required=False, allow_blank=True)
