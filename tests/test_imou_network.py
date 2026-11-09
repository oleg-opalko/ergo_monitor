
import asyncio
import json

from app.monitors.imou_api import ImouApiClient


DEVICE_ID = "73A7CBJPSFC3E82"


async def main():
    client = ImouApiClient()

    result = await client.request(
        "v2/device.network.get",
        {
            "deviceId": DEVICE_ID,
        },
    )

    print("\nМережеві дані камери Imou:\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))

    print("\nОсновні параметри:")
    for field in (
        "deviceIp",
        "deviceInnerIp",
        "mac",
        "deviceModel",
        "productId",
    ):
        print(f"{field}: {result.get(field)}")


if __name__ == "__main__":
    asyncio.run(main())
