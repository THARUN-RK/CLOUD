"""Registry mapping provider slugs to CloudProviderAdapter instances."""

from app.providers.aws_adapter import AWSAdapter
from app.providers.azure_adapter import AzureAdapter
from app.providers.base import CloudProviderAdapter
from app.providers.digitalocean_adapter import DigitalOceanAdapter
from app.providers.flyio_adapter import FlyIOAdapter
from app.providers.gcp_adapter import GCPAdapter
from app.providers.netlify_adapter import NetlifyAdapter
from app.providers.railway_adapter import RailwayAdapter
from app.providers.render_adapter import RenderAdapter
from app.providers.vercel_adapter import VercelAdapter

ADAPTER_REGISTRY: dict[str, CloudProviderAdapter] = {
    "render": RenderAdapter(),
    "aws": AWSAdapter(),
    "gcp": GCPAdapter(),
    "azure": AzureAdapter(),
    "vercel": VercelAdapter(),
    "netlify": NetlifyAdapter(),
    "railway": RailwayAdapter(),
    "flyio": FlyIOAdapter(),
    "digitalocean": DigitalOceanAdapter(),
}


def get_adapter(provider: str) -> CloudProviderAdapter | None:
    return ADAPTER_REGISTRY.get(provider.lower())
