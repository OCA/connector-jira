# Copyright 2019 Camptocamp SA
# Copyright 2019 Brainbean Apps (https://brainbeanapps.com)
# Copyright 2026 Camptocamp SA
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

import json
from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock, patch

from freezegun import freeze_time

from odoo.addons.connector_jira.tests.test_import_analytic_line import (
    TestImportWorklogBase,
)


class TestImportWorklogStatus(TestImportWorklogBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.backend_record.write(
            {
                "jira_company_team_id": 1,
                "tempo_ws_backend_id": cls.env.ref(
                    "connector_jira_tempo_base.tempo_timesheet_europe_ws"
                ).id,
            }
        )

    def _tempo_response(self, method, url_params, **kwargs):
        endpoint = url_params["endpoint"]
        if endpoint == "worklogs/jira-to-tempo":
            return json.dumps(
                {"results": [{"jiraWorklogId": 10000, "tempoWorklogId": 20000}]}
            )
        if endpoint == "worklogs/20000":
            return json.dumps(
                {
                    "tempoWorklogId": 20000,
                    "author": {"accountId": "gbaconnier"},
                    "description": "Testing Tempo approval",
                }
            )
        if endpoint.startswith("timesheet-approvals/user/"):
            return json.dumps({"status": {"key": "OPEN"}})
        if endpoint.startswith("timesheet-approvals/team/"):
            return json.dumps(
                {
                    "results": [
                        {
                            "period": {"from": "2019-05-06", "to": "2019-05-12"},
                            "user": {"accountId": "gbaconnier"},
                            "status": {"key": self.approval_status},
                        }
                    ]
                }
            )
        raise AssertionError(f"Unexpected Tempo request: {method} {endpoint}")

    def _import_worklog(self):
        issue = {
            "id": "10000",
            "key": "TEST-1",
            "fields": {
                "project": {"id": "10000"},
                "issuetype": {"id": self.epic_issue_type.external_id},
            },
        }
        worklog = {
            "id": "10000",
            "issueId": "10000",
            "author": {"accountId": "gbaconnier"},
            "started": "2019-05-08T10:00:00.000+0000",
            "timeSpentSeconds": 3600,
            "comment": "Testing Tempo approval",
        }
        client = Mock()
        client.issue.return_value = SimpleNamespace(raw=issue)
        client.worklog.return_value = SimpleNamespace(raw=worklog)
        backend = self.backend_record.tempo_ws_backend_id
        with (
            patch.object(
                type(self.backend_record), "get_api_client", return_value=client
            ),
            patch.object(type(backend), "call", side_effect=self._tempo_response),
        ):
            return self._setup_import_worklog(self.task, "10000", "10000")

    @freeze_time("2019-05-09 09:34:42")
    def test_import_worklog_status(self):
        binding = self._import_worklog()
        self.assertRecordValues(
            binding,
            [
                {
                    "date": date(2019, 5, 8),
                    "employee_id": self.env.user.employee_id.id,
                    "external_id": "10000",
                    "name": "Testing Tempo approval",
                    "project_id": self.project.id,
                    "task_id": self.task.id,
                    "unit_amount": 1.0,
                    "user_id": self.env.user.id,
                    "jira_tempo_status": "open",
                }
            ],
        )
        report = self.env["timesheets.analysis.report"].browse(binding.odoo_id.id)
        self.assertEqual(report.jira_tempo_status, "open")

    def _test_sync_status(self, state):
        binding = self._import_worklog()
        self.approval_status = state
        backend = self.backend_record.tempo_ws_backend_id
        with patch.object(
            type(backend), "call", side_effect=self._tempo_response
        ) as call:
            self.backend_record._scheduler_sync_tempo_timesheets_approval_status()
            call.assert_called_once_with(
                "get",
                url_params={"endpoint": "timesheet-approvals/team/1?from=2019-04-29"},
            )
        self.assertEqual(binding.jira_tempo_status, state.lower())

    @freeze_time("2019-05-09 09:34:42")
    def test_import_worklog_status_update(self):
        self._test_sync_status("IN_REVIEW")

    @freeze_time("2019-05-09 09:34:42")
    def test_import_worklog_status_update2(self):
        self._test_sync_status("APPROVED")

    def test_mapper_without_approval(self):
        with self.backend_record.work_on("jira.account.analytic.line") as work:
            mapper = work.component(usage="import.mapper")
            self.assertEqual(
                mapper.tempo_timesheets_approval({}), {"jira_tempo_status": "open"}
            )

    def test_sync_limits_timesheets_to_period_and_users(self):
        binding = self._import_worklog()
        backend = self.backend_record
        self.assertIn(
            binding.odoo_id,
            backend._get_ts_lines("2019-05-06", "2019-05-12", self.env.user.ids),
        )
        self.assertNotIn(
            binding.odoo_id,
            backend._get_ts_lines("2019-05-09", "2019-05-12", self.env.user.ids),
        )
        self.assertNotIn(
            binding.odoo_id, backend._get_ts_lines("2019-05-06", "2019-05-12", [])
        )
