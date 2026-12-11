from rest_framework import serializers

from monitoring.models import Organization, Site


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ("id", "name", "slug", "created_at")
        read_only_fields = fields


class SiteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Site
        fields = ("id", "name", "location", "is_active", "created_at")
        read_only_fields = fields


class AgentCheckResultInputSerializer(serializers.Serializer):
    check_id = serializers.UUIDField()
    status = serializers.ChoiceField(choices=("online", "offline", "unknown"))
    latency_ms = serializers.IntegerField(required=False, allow_null=True, min_value=0)


class AgentReportSerializer(serializers.Serializer):
    results = AgentCheckResultInputSerializer(many=True, max_length=50)

    def validate_results(self, results):
        check_ids = [item["check_id"] for item in results]
        if len(check_ids) != len(set(check_ids)):
            raise serializers.ValidationError("A check may appear only once per report.")
        return results
