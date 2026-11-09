
import asyncio
import json

from app.monitors.imou_api import ImouApiClient


async def main():
    client = ImouApiClient()

    result = await client.request(
        "v2/device.detail.page",
        {
            "page": 1,
            "pageSize": 50,
            "source": "bindAndShare",
        },
    )

    devices = result.get("deviceList", [])

    print(f"\nЗнайдено пристроїв в Imou Cloud: {len(devices)}\n")

    for device in devices:
        print(json.dumps({
            "deviceId": device.get("deviceId"),
            "deviceName": device.get("deviceName"),
            "deviceModel": device.get("deviceModel"),
            "deviceStatus": device.get("deviceStatus"),
            "source": device.get("source"),
            "channelList": device.get("channelList", []),
        }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
