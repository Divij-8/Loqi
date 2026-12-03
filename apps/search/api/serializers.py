from rest_framework import serializers

from apps.companies.models import Company
from apps.contacts.models import Contact
from apps.ingestion.models import DataSource
from apps.leads.models import Lead


class CompanySummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = (
            "id",
            "name",
            "website",
            "domain",
            "industry",
            "sub_industry",
            "employee_count",
            "company_size",
            "country",
            "state",
            "city",
            "address",
            "linkedin_url",
            "description",
        )


class ContactSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Contact
        fields = (
            "id",
            "first_name",
            "last_name",
            "full_name",
            "job_title",
            "department",
            "seniority",
            "business_email",
            "phone_number",
            "linkedin_url",
        )


class DataSourceSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = DataSource
        fields = ("id", "name", "provider")


class LeadSearchItemSerializer(serializers.ModelSerializer):
    status = serializers.CharField(source="lead_status")
    company = CompanySummarySerializer(allow_null=True)
    contact = ContactSummarySerializer(allow_null=True)
    data_source = DataSourceSummarySerializer(allow_null=True)

    class Meta:
        model = Lead
        fields = ("id", "status", "company", "contact", "data_source", "created_at", "updated_at")


class LeadSearchPaginationSerializer(serializers.Serializer):
    page = serializers.IntegerField()
    page_size = serializers.IntegerField()
    total = serializers.IntegerField()
    total_pages = serializers.IntegerField()


class LeadSearchResponseSerializer(serializers.Serializer):
    items = LeadSearchItemSerializer(many=True)
    pagination = LeadSearchPaginationSerializer()
