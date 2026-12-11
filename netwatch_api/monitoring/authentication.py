import hashlib

from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

from monitoring.models import Agent


class AgentTokenAuthentication(BaseAuthentication):
    keyword = b"bearer"

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts:
            return None
        if len(parts) != 2 or parts[0].lower() != self.keyword:
            raise AuthenticationFailed("Invalid agent authorization header.")
        try:
            token = parts[1].decode("ascii")
        except UnicodeDecodeError as exc:
            raise AuthenticationFailed("Invalid agent token.") from exc
        if not 32 <= len(token) <= 128:
            raise AuthenticationFailed("Invalid agent token.")

        token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
        agent = Agent.objects.select_related("site").filter(
            token_hash=token_hash,
            is_active=True,
            site__is_active=True,
            site__organization__is_active=True,
        ).first()
        if agent is None:
            raise AuthenticationFailed("Invalid agent token.")
        return agent, None

    def authenticate_header(self, request):
        return "Bearer"
