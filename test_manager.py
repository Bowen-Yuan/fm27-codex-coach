"""Offline tests. No game window, Codex login or live save required."""

import csv
import io
import unittest

from export_matches import export
from unittest.mock import Mock, patch

import manager
import match_clock


class MatchExportTests(unittest.TestCase):
    def test_dates_and_zero_shots(self):
        from datetime import date
        day = date(2030, 1, 5)
        out = io.StringIO()
        export([dict(date="2030-01-04"), dict(date="2030-01-05", shotsFor=0, opponent="=Test"),
                dict(date="2030-01-05", shotsFor=3, expectedGoalsFor=0.49)], day, day, out)
        out.seek(0)
        rows = list(csv.DictReader(out))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["xGPerShot"], "")
        self.assertEqual(rows[0]["opponent"], "'=Test")
        self.assertEqual(rows[1]["xGPerShot"], "0.163")


class MailTests(unittest.TestCase):
    def test_pagination_and_priority(self):
        game = Mock()
        messages = [{"id": i} for i in range(103)]
        messages[101]["isImportant"] = True
        messages[102]["mustReply"] = True
        game.call.side_effect = [
            {"total": 130, "unread": 103, "messages": batch}
            for batch in [messages[:100], messages[100:]]
        ]
        rows = manager.inbox(game, True)
        self.assertEqual(len(rows), 103)
        self.assertEqual([m["id"] for m in rows[:2]], [101, 102])
        self.assertEqual(game.call.call_args.args[1]["skip"], 100)

    @patch("manager.identity", return_value=("A", "Club", "2030-01-01"))
    @patch("manager.inbox", return_value=[{"mustReply": True}])
    @patch("manager.GameButton")
    @patch("builtins.print")
    def test_no_clear_with_mandatory_reply(self, output, button, inbox, identity):
        with self.assertRaises(RuntimeError):
            manager.review_mail(Mock(), Mock(all=True, mark_read=True))
        button.assert_not_called()

    @patch("manager.identity", return_value=("A", "Club", "2030-01-01"))
    @patch("manager.inbox", side_effect=[[{"id": 1}], [{"id": 2}]])
    @patch("manager.GameButton")
    @patch("builtins.print")
    def test_new_mail_cancels_click(self, output, button, inbox, identity):
        with self.assertRaises(RuntimeError):
            manager.review_mail(Mock(), Mock(all=True, mark_read=True))
        button.return_value.click.assert_not_called()

    def test_no_raw_commit_or_hidden_flags(self):
        game = Mock()
        for args in [{"Apply": True}, {"includeHidden": True}]:
            with self.assertRaises(ValueError):
                manager.send(game, "continue_game", args)
        manager.send(game, "search_database", {"query": "Test"})
        game.pipe.request.assert_not_called()

    @patch("manager.identity", side_effect=[("A", "Club", "d"), ("B", "Club", "d")])
    @patch("manager.send", return_value={"next": "Advance"})
    @patch("manager.yes", return_value=True)
    @patch("manager.show")
    def test_save_changed(self, output, yes, send, identity):
        with self.assertRaises(RuntimeError):
            manager.call(Mock(), "continue_game", {}, True)
        send.assert_called_once()

    @patch("manager.identity", return_value=("A", "Club", "d"))
    @patch("manager.send", return_value={"next": "GameScreen"})
    @patch("manager.yes")
    @patch("manager.show")
    def test_no_continue_on_game_screen(self, output, yes, send, identity):
        manager.call(Mock(), "continue_game", {}, True)
        send.assert_called_once()
        yes.assert_not_called()


def tick(t, phase="FirstHalf"):
    return {"MatchTime": t, "MatchStatePeriod": phase}


class ClockTests(unittest.TestCase):
    @patch("match_clock.time.sleep")
    def test_one_click_and_readback(self, sleep):
        button = Mock()
        with patch("match_clock.read_clock", side_effect=[tick("14:58"), tick("15:01"), tick("15:04")]):
            self.assertEqual(match_clock.watch(15, button)["MatchTime"], "15:04")
        button.click.assert_called_once()

    @patch("match_clock.time.sleep")
    def test_stale_clock(self, sleep):
        for series in ([tick("15:00")], [tick("14:59"), tick("16:30")],
                       [tick("14:51"), tick("00:00")], [tick("15:00", "HalfTime")]):
            button = Mock()
            with patch("match_clock.read_clock", side_effect=series), self.assertRaises(RuntimeError):
                match_clock.watch(15, button)
            button.click.assert_not_called()


if __name__ == "__main__":
    unittest.main()
