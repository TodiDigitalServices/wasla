"""Wasla: send one push message to FCM, Huawei HMS Push Kit or Apple APNs.

    from wasla import Wasla, FcmProvider, HmsProvider, ApnsProvider

    wasla = Wasla(fcm=FcmProvider(service_account="firebase.json"))
    result = await wasla.send({"provider": "fcm", "token": "..."}, {"title": "Hi", "body": "..."})
"""

from .providers.apns import ApnsProvider
from .providers.fcm import FcmProvider
from .providers.hms import HmsProvider
from .types import Device, Message, Provider, PushProvider, SendResult
from .wasla import Wasla, invalid_tokens

__version__ = "0.1.0"

__all__ = [
    "ApnsProvider",
    "Device",
    "FcmProvider",
    "HmsProvider",
    "Message",
    "Provider",
    "PushProvider",
    "SendResult",
    "Wasla",
    "invalid_tokens",
    "__version__",
]
