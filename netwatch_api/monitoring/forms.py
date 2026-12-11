from django import forms

from monitoring.models import Device, ImouIntegration, Membership, Organization, Site


def manageable_organizations(user):
    return Organization.objects.filter(
        is_active=True,
        memberships__user=user,
        memberships__role__in=(Membership.Role.OWNER, Membership.Role.ADMIN),
    ).distinct()


def manageable_sites(user):
    return Site.objects.filter(
        organization__is_active=True,
        organization__memberships__user=user,
        organization__memberships__role__in=(
            Membership.Role.OWNER,
            Membership.Role.ADMIN,
        ),
    ).distinct()


class SiteCreateForm(forms.ModelForm):
    organization = forms.ModelChoiceField(queryset=Organization.objects.none())

    class Meta:
        model = Site
        fields = ("organization", "name", "location")

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["organization"].queryset = manageable_organizations(user)


class DeviceCreateForm(forms.ModelForm):
    site = forms.ModelChoiceField(queryset=Site.objects.none())

    class Meta:
        model = Device
        fields = ("site", "name", "kind", "external_id")

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["site"].queryset = manageable_sites(user)
        self.fields["external_id"].label = "Imou camera ID"
        self.fields["external_id"].help_text = (
            "When provided for a camera, an active Imou Cloud check is created."
        )


class ImouIntegrationForm(forms.Form):
    organization = forms.ModelChoiceField(queryset=Organization.objects.none())
    app_id = forms.CharField(max_length=200, label="Imou App ID")
    app_secret = forms.CharField(
        label="Imou App Secret",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["organization"].queryset = manageable_organizations(user)

    def save(self):
        from monitoring.imou_credentials import encrypt_secret

        return ImouIntegration.objects.update_or_create(
            organization=self.cleaned_data["organization"],
            defaults={
                "app_id": self.cleaned_data["app_id"].strip(),
                "encrypted_app_secret": encrypt_secret(
                    self.cleaned_data["app_secret"]
                ),
                "encrypted_access_token": "",
                "token_expires_at": None,
                "is_active": True,
            },
        )
