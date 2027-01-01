import unittest

from kind_lab import resources


class KindProfile(unittest.TestCase):
    def test_service_selectors(self):
        items = list(resources("servers"))
        services = {x["metadata"]["name"]: x["spec"] for x in items if x["kind"] == "Service"}
        self.assertEqual(set(services), {"payment", "relay", "ledger"})
        self.assertEqual(len(items), 6)
        for item in items:
            if item["kind"] == "Deployment":
                template = item["spec"]["template"]
                container = template["spec"]["containers"][0]
                service = services[container["command"][-1]]
                self.assertEqual(service["selector"], template["metadata"]["labels"])
                self.assertEqual(service["type"], "ClusterIP")
                self.assertEqual(service["ports"][0]["port"], 8080)
                self.assertEqual(container["readinessProbe"]["exec"]["command"][-3:],
                                 ["health", "--check-role", container["command"][-1]])

    def test_restricted_pods(self):
        for item in [*resources("servers"), *resources("probe")]:
            if item["kind"] == "Service":
                continue
            spec = item["spec"]["template"]["spec"]
            self.assertFalse(spec["automountServiceAccountToken"])
            self.assertTrue(spec["securityContext"]["runAsNonRoot"])
            self.assertTrue(spec["containers"][0]["securityContext"]["readOnlyRootFilesystem"])
            self.assertEqual(spec["containers"][0]["imagePullPolicy"], "Never")

    def test_no_retry_masks_a_failed_drill(self):
        job, = resources("probe")
        self.assertEqual(job["spec"]["backoffLimit"], 0)
        self.assertEqual(job["spec"]["template"]["spec"]["restartPolicy"], "Never")
        self.assertEqual(job["spec"]["activeDeadlineSeconds"], 60)
