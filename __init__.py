"""DeFizzle for ComfyUI."""

from .nodes import DeFizzle, DeFizzleMonitor

WEB_DIRECTORY = "./web"
NODE_CLASS_MAPPINGS = {"DeFizzle": DeFizzle, "DeFizzleMonitor": DeFizzleMonitor}
NODE_DISPLAY_NAME_MAPPINGS = {
    "DeFizzle": "DeFizzle",
    "DeFizzleMonitor": "DeFizzle Monitor",
}
