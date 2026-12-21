from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
import unittest

from ariadne import graphql_sync
from graphql import GraphQLError

from main import TranscriptionChunk

_TEST_IMPORT_DIR = tempfile.TemporaryDirectory()
os.environ.setdefault("AUDIOLAB_DB_PATH", str(Path(_TEST_IMPORT_DIR.name) / "import.db"))

import server
from server import MultiStreamManager, SessionStatus, SharedASRExecutor
from storage import AudioLabStore, has_driver_overrides, resolve_effective_config


class StorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "test.db"
        self.store = AudioLabStore(self.db_path)

    def tearDown(self) -> None:
        self.store.close()
        self.tmpdir.cleanup()

    def test_default_settings_and_update(self) -> None:
        settings = self.store.get_global_settings()
        self.assertEqual(settings["model_id"], "Qwen/Qwen3-ASR-0.6B")
        self.assertEqual(settings["language"], "English")
        self.assertEqual(settings["chunk_size_sec"], 4.0)

        updated = self.store.update_global_settings(
            language=None,
            chunk_size_sec=2.5,
            overlap_sec=0.25,
        )
        self.assertIsNone(updated["language"])
        self.assertEqual(updated["chunk_size_sec"], 2.5)
        self.assertEqual(updated["overlap_sec"], 0.25)

    def test_create_team_creates_two_drivers_and_enforces_slot_constraint(self) -> None:
        team = self.store.create_team(
            name="Scuderia Test",
            color="#ef4444",
            driver1={"name": "Driver One", "car_number": "16", "hls_url": "file:///d1.wav"},
            driver2={"name": "Driver Two", "car_number": "44", "hls_url": "file:///d2.wav"},
        )
        self.assertEqual(len(team["drivers"]), 2)
        self.assertEqual([d["slot"] for d in team["drivers"]], [1, 2])

        # Database constraint rejects slot 3 and duplicate slot 1
        with sqlite3.connect(self.db_path) as conn:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "INSERT INTO driver_streams (id, team_id, slot, name) VALUES (?, ?, ?, ?)",
                    ("bad-slot-3", team["id"], 3, "Third Driver"),
                )
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "INSERT INTO driver_streams (id, team_id, slot, name) VALUES (?, ?, ?, ?)",
                    ("dup-slot-1", team["id"], 1, "Dup Driver"),
                )

    def test_three_state_language_override_and_clear_overrides(self) -> None:
        settings = self.store.get_global_settings()
        team = self.store.create_team(
            name="Override Team",
            color="#38bdf8",
            driver1={"name": "Inherit"},
            driver2={"name": "Auto", "language": "", "chunk_size_sec": 2.0},
        )
        d1, d2 = team["drivers"]
        self.assertFalse(has_driver_overrides(d1))
        self.assertEqual(resolve_effective_config(d1, settings)["language"], "English")

        self.assertTrue(has_driver_overrides(d2))
        eff2 = resolve_effective_config(d2, settings)
        self.assertIsNone(eff2["language"])  # explicit auto-detect override
        self.assertEqual(eff2["chunk_size_sec"], 2.0)

        d2_custom = self.store.update_driver_stream(d2["id"], language="Spanish")
        assert d2_custom is not None
        self.assertEqual(resolve_effective_config(d2_custom, settings)["language"], "Spanish")

        d2_reset = self.store.update_driver_stream(d2["id"], clear_overrides=True)
        assert d2_reset is not None
        self.assertFalse(has_driver_overrides(d2_reset))
        self.assertEqual(resolve_effective_config(d2_reset, settings)["language"], "English")

    def test_chunks_persist_across_reopen_and_cascade_delete(self) -> None:
        team = self.store.create_team(
            name="Persist Team",
            color="#22c55e",
            driver1={"name": "A"},
            driver2={"name": "B"},
        )
        d1, d2 = team["drivers"]
        self.store.append_chunk(
            stream_id=d1["id"],
            team_id=team["id"],
            chunk_index=1,
            text="Box this lap",
            language="English",
            timestamp=datetime.now(timezone.utc).isoformat(),
            duration_sec=0.42,
        )
        self.store.append_chunk(
            stream_id=d2["id"],
            team_id=team["id"],
            chunk_index=1,
            text="Copy box",
            language="English",
            timestamp=datetime.now(timezone.utc).isoformat(),
            duration_sec=0.31,
        )
        self.store.close()

        reopened = AudioLabStore(self.db_path)
        try:
            loaded = reopened.get_team(team["id"])
            assert loaded is not None
            self.assertEqual(reopened.get_next_chunk_index(d1["id"]), 1)
            self.assertEqual(loaded["drivers"][0]["chunks"][0]["text"], "Box this lap")
            self.assertEqual(loaded["drivers"][1]["chunks"][0]["text"], "Copy box")

            reopened.clear_stream_chunks(d1["id"])
            self.assertEqual(reopened.get_next_chunk_index(d1["id"]), 0)
            self.assertEqual(reopened.get_next_chunk_index(d2["id"]), 1)

            reopened.clear_team_chunks(team["id"])
            self.assertEqual(reopened.get_next_chunk_index(d2["id"]), 0)

            self.assertTrue(reopened.delete_team(team["id"]))
            self.assertIsNone(reopened.get_team(team["id"]))
            self.assertIsNone(reopened.get_driver_stream(d1["id"]))
        finally:
            self.store = reopened


class MultiStreamManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "mgr.db"
        self.store = AudioLabStore(self.db_path)

        self.seen_threads: set[int] = set()
        self.in_flight = 0
        self.max_in_flight = 0
        self.counter_lock = threading.Lock()

        def _fake_loader(model_id: str) -> str:
            tid = threading.get_ident()
            with self.counter_lock:
                self.seen_threads.add(tid)
            return f"loaded:{model_id}"

        def _fake_backend(session: str, wav_path: str, language: str | None) -> tuple[str, str | None]:
            tid = threading.get_ident()
            with self.counter_lock:
                self.seen_threads.add(tid)
                self.in_flight += 1
                self.max_in_flight = max(self.max_in_flight, self.in_flight)
            time.sleep(0.02)
            with self.counter_lock:
                self.in_flight -= 1
            return f"{wav_path}:{language or 'auto'}", language or "English"

        def _fake_stream_iter(
            hls_url: str,
            model_id: str,
            chunk_size_sec: float,
            overlap_sec: float,
            step_ms: int,
            language: str | None,
            *,
            transcribe_fn,
            start_index: int,
            stop_event: threading.Event,
            on_process,
            on_ready,
        ):
            on_ready()
            for i in range(1, 3):
                if stop_event.is_set():
                    break
                text, lang, elapsed = transcribe_fn(f"{hls_url}-c{i}", language)
                yield TranscriptionChunk(
                    index=start_index + i,
                    text=text,
                    language=lang,
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    duration_sec=round(elapsed, 3),
                )
                time.sleep(0.01)

        self.executor = SharedASRExecutor(
            model_loader=_fake_loader,
            transcribe_backend=_fake_backend,
        )
        self.manager = MultiStreamManager(
            store=self.store,
            executor=self.executor,
            stream_iter_fn=_fake_stream_iter,
        )

    def tearDown(self) -> None:
        self.manager.shutdown()
        self.store.close()
        self.tmpdir.cleanup()

    def test_four_concurrent_streams_serialize_inference_on_single_thread(self) -> None:
        t1 = self.manager.create_team(
            {
                "name": "Team A",
                "color": "#ef4444",
                "driver1": {"name": "A1", "hls_url": "a1"},
                "driver2": {"name": "A2", "hls_url": "a2", "language": ""},
            }
        )
        t2 = self.manager.create_team(
            {
                "name": "Team B",
                "color": "#38bdf8",
                "driver1": {"name": "B1", "hls_url": "b1", "language": "Spanish"},
                "driver2": {"name": "B2", "hls_url": "b2"},
            }
        )

        self.manager.start_all()
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            teams = self.manager.list_teams()
            total_chunks = sum(t["chunk_count"] for t in teams)
            active = sum(t["active_count"] for t in teams)
            if total_chunks == 8 and active == 0:
                break
            time.sleep(0.03)

        teams = self.manager.list_teams()
        self.assertEqual(sum(t["chunk_count"] for t in teams), 8)
        self.assertEqual(len(self.seen_threads), 1)
        self.assertEqual(self.max_in_flight, 1)

        # Verify override propagation
        a2_chunks = teams[0]["drivers"][1]["chunks"]
        self.assertTrue(all(c["text"].endswith(":auto") for c in a2_chunks))
        b1_chunks = teams[1]["drivers"][0]["chunks"]
        self.assertTrue(all(c["text"].endswith(":Spanish") for c in b1_chunks))

        # Re-start one driver and verify chunk index continues from 2 -> 3, 4
        d1_id = t1["drivers"][0]["id"]
        self.manager.start_driver_stream(d1_id)
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            d1 = self.manager.get_driver_stream(d1_id)
            assert d1 is not None
            if len(d1["chunks"]) == 4 and not d1["is_running"]:
                break
            time.sleep(0.03)
        d1 = self.manager.get_driver_stream(d1_id)
        assert d1 is not None
        self.assertEqual([c["index"] for c in d1["chunks"]], [1, 2, 3, 4])

        # Verify duplicate start rejection on empty team
        t_empty = self.manager.create_team(
            {
                "name": "No URLs",
                "driver1": {"name": "X"},
                "driver2": {"name": "Y"},
            }
        )
        with self.assertRaises(GraphQLError):
            self.manager.start_team(t_empty["id"])

        # Delete team cleanly
        self.assertTrue(self.manager.delete_team(t2["id"]))
        self.assertIsNone(self.manager.get_team(t2["id"]))

    def test_delete_team_while_streaming_does_not_fail(self) -> None:
        team = self.manager.create_team(
            {
                "name": "Temp Team",
                "driver1": {"name": "D1", "hls_url": "d1"},
                "driver2": {"name": "D2", "hls_url": "d2"},
            }
        )
        self.manager.start_team(team["id"])
        time.sleep(0.02)
        self.assertTrue(self.manager.delete_team(team["id"]))
        self.assertIsNone(self.manager.get_team(team["id"]))

    def test_clear_resets_stopped_status_to_idle(self) -> None:
        team = self.manager.create_team(
            {
                "name": "Clear Team",
                "driver1": {"name": "D1", "hls_url": "d1"},
                "driver2": {"name": "D2"},
            }
        )
        d1_id = team["drivers"][0]["id"]
        self.manager.start_driver_stream(d1_id)
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            d1 = self.manager.get_driver_stream(d1_id)
            assert d1 is not None
            if not d1["is_running"] and len(d1["chunks"]) == 2:
                break
            time.sleep(0.02)
        cleared = self.manager.clear_driver_chunks(d1_id)
        self.assertEqual(cleared["chunks"], [])
        self.assertEqual(cleared["status"], SessionStatus.IDLE)


class GraphQLSchemaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.prev_manager = server.manager
        test_store = AudioLabStore(Path(self.tmpdir.name) / "gql.db")
        server.manager = MultiStreamManager(store=test_store)

    def tearDown(self) -> None:
        server.manager.shutdown()
        server.manager.store.close()
        server.manager = self.prev_manager
        self.tmpdir.cleanup()

    def test_create_update_query_delete_team_via_graphql(self) -> None:
        success, result = graphql_sync(
            server.schema,
            {
                "query": """
                    mutation Create($input: CreateTeamInput!) {
                      createTeam(input: $input) {
                        id
                        name
                        color
                        drivers {
                          id
                          slot
                          name
                          carNumber
                          hasOverrides
                          effectiveConfig {
                            language
                            chunkSizeSec
                          }
                        }
                      }
                    }
                """,
                "variables": {
                    "input": {
                        "name": "McLaren",
                        "color": "#f97316",
                        "driver1": {"name": "Lando Norris", "carNumber": "4"},
                        "driver2": {
                            "name": "Oscar Piastri",
                            "carNumber": "81",
                            "language": "",
                            "chunkSizeSec": 3.0,
                        },
                    }
                },
            },
        )
        self.assertTrue(success, result)
        self.assertNotIn("errors", result)
        team = result["data"]["createTeam"]
        self.assertEqual(len(team["drivers"]), 2)
        self.assertFalse(team["drivers"][0]["hasOverrides"])
        self.assertEqual(team["drivers"][0]["effectiveConfig"]["language"], "English")
        self.assertTrue(team["drivers"][1]["hasOverrides"])
        self.assertIsNone(team["drivers"][1]["effectiveConfig"]["language"])
        self.assertEqual(team["drivers"][1]["effectiveConfig"]["chunkSizeSec"], 3.0)

        # Update driver 2 language override to Spanish, leaving chunkSizeSec untouched
        d2_id = team["drivers"][1]["id"]
        success, upd = graphql_sync(
            server.schema,
            {
                "query": """
                    mutation UpdateDriver($id: ID!, $input: DriverUpdateInput!) {
                      updateDriverStream(id: $id, input: $input) {
                        id
                        language
                        chunkSizeSec
                        effectiveConfig {
                          language
                          chunkSizeSec
                        }
                      }
                    }
                """,
                "variables": {"id": d2_id, "input": {"language": "French"}},
            },
        )
        self.assertTrue(success, upd)
        self.assertNotIn("errors", upd)
        self.assertEqual(upd["data"]["updateDriverStream"]["effectiveConfig"]["language"], "French")
        self.assertEqual(upd["data"]["updateDriverStream"]["effectiveConfig"]["chunkSizeSec"], 3.0)

        # Update team + driver1/driver2 through GraphQL (exercises Ariadne driver_1/driver_2 conversion)
        success, upd_team = graphql_sync(
            server.schema,
            {
                "query": """
                    mutation UpdateTeam($id: ID!, $input: UpdateTeamInput!) {
                      updateTeam(id: $id, input: $input) {
                        id
                        name
                        drivers {
                          slot
                          name
                          carNumber
                        }
                      }
                    }
                """,
                "variables": {
                    "id": team["id"],
                    "input": {
                        "name": "McLaren F1",
                        "driver1": {"carNumber": "1"},
                        "driver2": {"name": "Oscar P."},
                    },
                },
            },
        )
        self.assertTrue(success, upd_team)
        self.assertNotIn("errors", upd_team)
        self.assertEqual(upd_team["data"]["updateTeam"]["name"], "McLaren F1")
        self.assertEqual(upd_team["data"]["updateTeam"]["drivers"][0]["carNumber"], "1")
        self.assertEqual(upd_team["data"]["updateTeam"]["drivers"][1]["name"], "Oscar P.")

        # Delete team
        success, deleted = graphql_sync(
            server.schema,
            {
                "query": "mutation Del($id: ID!) { deleteTeam(id: $id) }",
                "variables": {"id": team["id"]},
            },
        )
        self.assertTrue(success, deleted)
        self.assertTrue(deleted["data"]["deleteTeam"])


if __name__ == "__main__":
    unittest.main()
