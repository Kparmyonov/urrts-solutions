"""Reconstruct the first contested order from the original audit MCAP."""

import json
import sys
import rosbag2_py as bag
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message

reader = bag.SequentialReader()
reader.open(
    bag.StorageOptions(uri=sys.argv[1], storage_id="mcap"), bag.ConverterOptions("", "")
)
types = {t.name: get_message(t.type) for t in reader.get_all_topics_and_types()}
t = 0
for_order = "o006"
while reader.has_next():
    topic, raw, _ = reader.read_next()
    if topic not in (
        "/clock",
        "/fleet/events",
        "/r2/radio_in",
        "/r4/radio_in",
        "/r2/radio_out",
        "/r4/radio_out",
    ):
        continue
    m = deserialize_message(raw, types[topic])
    if topic == "/clock":
        t = round(m.clock.sec + m.clock.nanosec / 1e9, 3)
        if t > 4.5:
            break
    elif topic == "/fleet/events":
        if json.loads(m.data)["order"] == for_order:
            print(t, topic, m.data)
    elif m.topic == "cbba":
        s = json.loads(m.payload)
        print(
            t,
            topic,
            m.sender,
            round(s["stamp"], 3),
            s["z"].get(for_order, "-"),
            round(s["y"].get(for_order, 0), 4),
            for_order in s["committed"],
        )
