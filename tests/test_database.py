import unittest

from bot.database import Database
from bot.matching import create_assignments


class TestDatabase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.db = Database(":memory:")
        await self.db.connect()

    async def asyncTearDown(self) -> None:
        await self.db.close()

    async def test_full_game_lifecycle_and_anon_chat(self) -> None:
        game = await self.db.create_game(
            chat_id=-100123456,
            chat_title="Друзі",
            title="Новий рік",
            creator_id=1,
        )
        self.assertEqual(game.status, "open")

        self.assertTrue(await self.db.add_participant(game.id, 1, "Аня", "anya"))
        self.assertFalse(await self.db.add_participant(game.id, 1, "Аня Оновлена", "anya"))
        self.assertTrue(await self.db.add_participant(game.id, 2, "Богдан", None))
        self.assertTrue(await self.db.add_participant(game.id, 3, "Віка", "vika"))
        self.assertTrue(await self.db.add_participant(game.id, 4, "Діма", "dima"))
        self.assertTrue(await self.db.remove_participant(game.id, 4))

        participants = await self.db.list_participants(game.id)
        self.assertEqual([p.user_id for p in participants], [1, 2, 3])
        self.assertEqual(participants[0].full_name, "Аня Оновлена")

        assignments = create_assignments([p.user_id for p in participants])
        self.assertTrue(await self.db.save_draw(game.id, assignments))
        # Second draw attempt must be rejected atomically
        self.assertFalse(await self.db.save_draw(game.id, assignments))

        # Check forward and reverse lookup for anonymous chat
        santa_view = await self.db.get_assignment_for_santa(game.id, 1)
        self.assertIsNotNone(santa_view)
        assert santa_view is not None
        self.assertEqual(santa_view.receiver.user_id, assignments[1])

        receiver_view = await self.db.get_santa_for_receiver(game.id, assignments[1])
        self.assertIsNotNone(receiver_view)
        assert receiver_view is not None
        self.assertEqual(receiver_view.giver.user_id, 1)

        msg_id = await self.db.log_anon_message(
            game_id=game.id,
            sender_id=1,
            recipient_id=assignments[1],
            direction="santa_to_target",
            content_type="text",
            body="Що ти любиш із солодощів?",
        )
        self.assertGreater(msg_id, 0)

        user_games = await self.db.get_user_active_games(1)
        self.assertEqual(len(user_games), 1)
        self.assertEqual(user_games[0].receiver.user_id, assignments[1])

        self.assertTrue(await self.db.cancel_game(game.id))
        self.assertIsNone(await self.db.get_active_game_by_chat(-100123456))

    async def test_one_time_prize_claim(self) -> None:
        won1, winner1 = await self.db.claim_prize("first_2027:-100", 10, "Аня", "anya", -100)
        self.assertTrue(won1)
        self.assertEqual(winner1.user_id, 10)

        won2, winner2 = await self.db.claim_prize("first_2027:-100", 20, "Богдан", None, -100)
        self.assertFalse(won2)
        self.assertEqual(winner2.user_id, 10)
        self.assertEqual(winner2.full_name, "Аня")

        # Separate chat has its own independent first winner
        won3, winner3 = await self.db.claim_prize("first_2027:-200", 20, "Богдан", None, -200)
        self.assertTrue(won3)
        self.assertEqual(winner3.user_id, 20)

    async def test_chat_stats_words_and_roast_toggle(self) -> None:
        self.assertTrue(await self.db.is_roast_enabled(-500))
        await self.db.set_roast_enabled(-500, False)
        self.assertFalse(await self.db.is_roast_enabled(-500))

        await self.db.record_user_message(
            chat_id=-500,
            user_id=7,
            full_name="Іван",
            username="ivan",
            swear_delta=2,
            typo_delta=1,
            caps_delta=1,
            words=["піца", "піца", "санта"],
        )
        await self.db.record_user_message(
            chat_id=-500,
            user_id=7,
            full_name="Іван",
            username="ivan",
            swear_delta=0,
            typo_delta=2,
            caps_delta=0,
            words=["піца", "крони"],
        )

        stats = await self.db.get_user_chat_stats(-500, 7)
        self.assertIsNotNone(stats)
        assert stats is not None
        self.assertEqual(stats.messages_count, 2)
        self.assertEqual(stats.swear_count, 2)
        self.assertEqual(stats.typo_count, 3)
        self.assertEqual(stats.caps_count, 1)

        top = await self.db.get_user_top_words(-500, 7, limit=3)
        self.assertEqual(top[0], ("піца", 3))

        found_by_name = await self.db.find_user_in_chat(-500, "іван")
        self.assertIsNotNone(found_by_name)
        assert found_by_name is not None
        self.assertEqual(found_by_name.user_id, 7)

        found_by_username = await self.db.find_user_in_chat(-500, "@IVAN")
        self.assertIsNotNone(found_by_username)
        assert found_by_username is not None
        self.assertEqual(found_by_username.user_id, 7)

    async def test_group_theme_backup_and_restore(self) -> None:
        self.assertIsNone(await self.db.get_active_theme(-777))
        await self.db.save_active_theme(-777, "omnissiah", "Друзі", b"\xff\xd8\xffdemo")
        # Re-activating must NOT overwrite the original backup
        await self.db.save_active_theme(-777, "omnissiah", "⚙️ Храм Омніссії", b"other")

        backup = await self.db.pop_active_theme(-777)
        self.assertIsNotNone(backup)
        assert backup is not None
        self.assertEqual(backup.original_title, "Друзі")
        self.assertEqual(backup.original_photo, b"\xff\xd8\xffdemo")
        self.assertIsNone(await self.db.get_active_theme(-777))

    async def test_wishlist_visible_only_to_santa(self) -> None:
        game = await self.db.create_game(-999, "Сім'я", "Новий рік", 1)
        await self.db.add_participant(game.id, 1, "Аня", "anya")
        await self.db.add_participant(game.id, 2, "Богдан", None)
        await self.db.add_participant(game.id, 3, "Віка", "vika")

        # User 2 sets wishlist before draw
        self.assertTrue(await self.db.set_wishlist(game.id, 2, "Хочу теплі шкарпетки і каву"))
        # Deterministic cycle: 1 -> 2 -> 3 -> 1 (so 1 is Santa for 2; 3 is NOT Santa for 2)
        self.assertTrue(await self.db.save_draw(game.id, {1: 2, 2: 3, 3: 1}))

        # Santa (1) sees receiver (2)'s wishlist
        santa_view = await self.db.get_assignment_for_santa(game.id, 1)
        self.assertIsNotNone(santa_view)
        assert santa_view is not None
        self.assertEqual(santa_view.receiver.wishlist, "Хочу теплі шкарпетки і каву")

        # Another player (3, whose target is 1) does NOT see user 2's wishlist
        other_games = await self.db.get_user_active_games(3)
        self.assertEqual(len(other_games), 1)
        self.assertIsNotNone(other_games[0].receiver)
        assert other_games[0].receiver is not None
        self.assertIsNone(other_games[0].receiver.wishlist)

        # Updating wishlist after draw is visible via reverse lookup for Santa notification
        self.assertTrue(await self.db.set_wishlist(game.id, 2, "Або крутий термос"))
        rev_view = await self.db.get_santa_for_receiver(game.id, 2)
        self.assertIsNotNone(rev_view)
        assert rev_view is not None
        self.assertEqual(rev_view.giver.user_id, 1)
        self.assertEqual(rev_view.receiver.wishlist, "Або крутий термос")

        # Clearing wishlist works cleanly
        self.assertTrue(await self.db.set_wishlist(game.id, 2, None))
        p2 = await self.db.get_participant(game.id, 2)
        self.assertIsNotNone(p2)
        assert p2 is not None
        self.assertIsNone(p2.wishlist)

    async def test_mode_reminders_quotes_notes_and_birthdays(self) -> None:
        from bot.handlers.everyday import parse_duration_seconds

        self.assertEqual(parse_duration_seconds("15m"), 900)
        self.assertEqual(parse_duration_seconds("2h30m"), 9000)
        self.assertEqual(parse_duration_seconds("1d"), 86400)
        self.assertIsNone(parse_duration_seconds("2s"))  # below 10s minimum
        self.assertIsNone(parse_duration_seconds("abc"))

        # Mode persistence (global + independent per-chat overrides)
        self.assertEqual(await self.db.get_bot_mode(), "santa")
        self.assertEqual(await self.db.get_chat_mode(-100), "santa")

        await self.db.set_chat_mode(-100, "everyday")
        await self.db.set_chat_mode(-200, "santa")
        self.assertEqual(await self.db.get_chat_mode(-100), "everyday")
        self.assertEqual(await self.db.get_chat_mode(-200), "santa")
        # Unconfigured chat falls back to global default
        self.assertEqual(await self.db.get_chat_mode(-300), "santa")

        await self.db.set_bot_mode("everyday")
        self.assertEqual(await self.db.get_bot_mode(), "everyday")
        self.assertEqual(await self.db.get_chat_mode(-300), "everyday")
        # Explicit per-chat overrides stay independent of global default
        self.assertEqual(await self.db.get_chat_mode(-200), "santa")
        self.assertEqual(dict(await self.db.list_chat_modes()), {-100: "everyday", -200: "santa"})

        # Reminders
        rem = await self.db.add_reminder(-10, 1, "Дмитро", "Kurafubu", "Тест", 1000)
        self.assertEqual(len(await self.db.list_user_reminders(-10, 1)), 1)
        self.assertEqual(await self.db.pop_due_reminders(999), [])
        due = await self.db.pop_due_reminders(1000)
        self.assertEqual([r.id for r in due], [rem.id])
        self.assertEqual(await self.db.pop_due_reminders(1001), [])

        # Quotes
        q = await self.db.add_quote(-10, 2, "Ваня", "vanya", "Легендарна фраза", 1)
        got = await self.db.get_random_quote(-10, author_query="ваня")
        self.assertIsNotNone(got)
        assert got is not None
        self.assertEqual(got.id, q.id)
        self.assertFalse(await self.db.delete_quote(-10, q.id, requester_id=99, is_admin=False))
        self.assertTrue(await self.db.delete_quote(-10, q.id, requester_id=1, is_admin=False))

        # Notes
        n = await self.db.add_note(-10, 1, "Дмитро", "Купити каву")
        self.assertEqual(len(await self.db.list_notes(-10)), 1)
        self.assertTrue(await self.db.delete_note(-10, n.id, requester_id=1))
        self.assertEqual(await self.db.list_notes(-10), [])

        # Birthdays (fires only once per year)
        await self.db.set_birthday(-10, 1, "Дмитро", "Kurafubu", 14, 5)
        self.assertEqual(len(await self.db.list_birthdays(-10)), 1)
        due_b = await self.db.pop_due_birthdays(14, 5, 2027)
        self.assertEqual(len(due_b), 1)
        self.assertEqual(await self.db.pop_due_birthdays(14, 5, 2027), [])
        self.assertEqual(len(await self.db.pop_due_birthdays(14, 5, 2028)), 1)

        # Meetups
        m = await self.db.create_meetup(-10, "П'ятниця бар", 1)
        await self.db.set_meetup_rsvp(m.id, 1, "Дмитро", "Kurafubu", "yes")
        await self.db.set_meetup_rsvp(m.id, 2, "Ваня", "vanya", "maybe")
        self.assertEqual(len(await self.db.list_meetup_rsvps(m.id)), 2)

        # Debts
        d = await self.db.add_debt(-10, 1, "Дмитро", 2, "Ваня", 250.0, "крон", "піца")
        self.assertEqual(len(await self.db.list_open_debts(-10)), 1)
        self.assertFalse(await self.db.mark_debt_paid(-10, d.id, requester_id=2, is_admin=False))
        self.assertTrue(await self.db.mark_debt_paid(-10, d.id, requester_id=1, is_admin=False))
        self.assertEqual(await self.db.list_open_debts(-10), [])

        # Duels
        await self.db.record_duel_result(-10, 1, "Дмитро", "Kurafubu", 2, "Ваня", "vanya", 245)
        board = await self.db.list_duel_leaderboard(-10)
        self.assertEqual(board[0].user_id, 1)
        self.assertEqual(board[0].best_ms, 245)

        # Daily titles
        created1, rec1 = await self.db.save_daily_title(-10, "2026-12-11", 1, "Дмитро", "Kurafubu", "Бос дня")
        self.assertTrue(created1)
        created2, rec2 = await self.db.save_daily_title(-10, "2026-12-11", 2, "Ваня", "vanya", "Інший")
        self.assertFalse(created2)
        self.assertEqual(rec2.user_id, 1)


if __name__ == "__main__":
    unittest.main()
