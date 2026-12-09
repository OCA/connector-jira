# Copyright 2026 Camptocamp SA
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
import json
from unittest.mock import patch

from odoo.exceptions import UserError

from odoo.addons.connector_jira.tests.common import JiraTransactionComponentCase


class TestTempoWorklogAdapter(JiraTransactionComponentCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.backend_record.tempo_ws_backend_id = cls.env.ref(
            "connector_jira_tempo_base.tempo_timesheet_europe_ws"
        )

    def test_map_jira_worklog_id(self):
        backend = self.backend_record.tempo_ws_backend_id
        response = json.dumps(
            {"results": [{"jiraWorklogId": 42, "tempoWorklogId": 84}]}
        )
        with (
            self.backend_record.work_on("jira.account.analytic.line") as work,
            patch.object(type(backend), "call", return_value=response) as call,
        ):
            adapter = work.component(usage="backend.adapter")
            self.assertEqual(adapter._tempo_worklog_id("42"), 84)
            call.assert_called_once_with(
                "post",
                url_params={"endpoint": "worklogs/jira-to-tempo"},
                json={"jiraWorklogIds": [42]},
            )

    def test_missing_mapping(self):
        backend = self.backend_record.tempo_ws_backend_id
        with (
            self.backend_record.work_on("jira.account.analytic.line") as work,
            patch.object(type(backend), "call", return_value='{"results": []}'),
        ):
            adapter = work.component(usage="backend.adapter")
            with self.assertRaisesRegex(UserError, "Could not find a matching record"):
                adapter._tempo_worklog_id(42)

    def test_read_tempo_worklog(self):
        backend = self.backend_record.tempo_ws_backend_id
        responses = [
            json.dumps({"results": [{"jiraWorklogId": 42, "tempoWorklogId": 84}]}),
            json.dumps({"tempoWorklogId": 84, "description": "Work done"}),
        ]
        with (
            self.backend_record.work_on("jira.account.analytic.line") as work,
            patch.object(type(backend), "call", side_effect=responses) as call,
        ):
            adapter = work.component(usage="backend.adapter")
            self.assertEqual(
                adapter.tempo_timesheets_read(42),
                {"tempoWorklogId": 84, "description": "Work done"},
            )
            self.assertEqual(call.call_args.args, ("get",))
            self.assertEqual(
                call.call_args.kwargs, {"url_params": {"endpoint": "worklogs/84"}}
            )
