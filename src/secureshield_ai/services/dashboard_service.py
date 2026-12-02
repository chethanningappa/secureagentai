from collections import Counter

from secureshield_ai.storage.audit_store import (
    AuditStore
)

store = AuditStore()


class DashboardService:

    def top_entities(self):

        events = store.load()

        counter = Counter()

        for event in events:

            counter[
                event["entity_type"]
            ] += event["entity_count"]

        return dict(
            counter.most_common()
        )

    def top_business_units(self):

        events = store.load()

        counter = Counter()

        for event in events:

            counter[
                event["business_unit"]
            ] += event["entity_count"]

        return dict(
            counter.most_common()
        )