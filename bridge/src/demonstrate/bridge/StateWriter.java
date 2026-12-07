package demonstrate.bridge;

import java.util.List;
import java.util.function.Predicate;

import com.google.common.collect.Multiset;
import com.google.gson.JsonArray;
import com.google.gson.JsonObject;

import forge.card.MagicColor;
import forge.game.GameEntityView;
import forge.game.GameLogEntry;
import forge.game.GameView;
import forge.game.card.CardView;
import forge.game.card.CardView.CardStateView;
import forge.game.card.CounterType;
import forge.game.combat.CombatView;
import forge.game.player.PlayerView;
import forge.game.spellability.StackItemView;
import forge.game.zone.ZoneType;
import forge.util.collect.FCollection;

/** Turns Forge's view objects into the JSON the app renders. Only what the local player may see is written. */
final class StateWriter {
    private static final String[] MANA_NAMES = { "W", "U", "B", "R", "G", "C" };
    private static final byte[] MANA_BYTES = { MagicColor.WHITE, MagicColor.BLUE, MagicColor.BLACK, MagicColor.RED,
            MagicColor.GREEN, MagicColor.COLORLESS };

    private final Predicate<CardView> mayView;

    StateWriter(Predicate<CardView> mayView) {
        this.mayView = mayView;
    }

    JsonObject game(GameView gv, PlayerView me, int logFrom) {
        JsonObject o = new JsonObject();
        o.addProperty("turn", gv.getTurn());
        o.addProperty("phase", gv.getPhase() == null ? null : gv.getPhase().name());
        o.addProperty("activePlayer", gv.getPlayerTurn() == null ? null : gv.getPlayerTurn().getId());
        o.addProperty("me", me == null ? null : me.getId());
        o.addProperty("gameOver", gv.isGameOver());

        JsonArray players = new JsonArray();
        if (gv.getPlayers() != null) {
            for (PlayerView p : gv.getPlayers()) {
                players.add(player(p, gv, me));
            }
        }
        o.add("players", players);

        JsonArray stack = new JsonArray();
        if (gv.getStack() != null) {
            for (StackItemView si : gv.getStack()) {
                stack.add(stackItem(si));
            }
        }
        o.add("stack", stack);
        o.add("combat", combat(gv.getCombat()));

        JsonArray log = new JsonArray();
        int logSize = logFrom;
        if (gv.getGameLog() != null) {
            // chronological; an undo can truncate the log, in which case resend from the new end
            List<GameLogEntry> all = gv.getGameLog().getAllEntries();
            logSize = all.size();
            for (int i = Math.min(logFrom, logSize); i < logSize; i++) {
                GameLogEntry e = all.get(i);
                if (e.message() != null && e.message().endsWith("has restored control over themself")) {
                    continue;   // Forge says this of every player as a game ends; it tells the reader nothing
                }
                JsonObject le = new JsonObject();
                le.addProperty("type", e.type().name());
                le.addProperty("text", BridgeGui.tidy(e.message()));
                log.add(le);
            }
        }
        o.add("log", log);
        o.addProperty("logSize", logSize);
        return o;
    }

    private JsonObject player(PlayerView p, GameView gv, PlayerView me) {
        JsonObject o = new JsonObject();
        o.addProperty("id", p.getId());
        o.addProperty("name", p.getName());
        o.addProperty("ai", p.isAI());
        o.addProperty("life", p.getLife());
        o.addProperty("lost", p.getHasLost());
        outcome(o, p, gv);
        o.addProperty("hasPriority", p.getHasPriority());
        o.add("counters", counters(p));

        JsonObject mana = new JsonObject();
        for (int i = 0; i < MANA_NAMES.length; i++) {
            int n = p.getMana(MANA_BYTES[i]);
            if (n > 0) {
                mana.addProperty(MANA_NAMES[i], n);
            }
        }
        o.add("mana", mana);

        o.addProperty("handCount", p.getZoneSize(ZoneType.Hand));
        o.addProperty("libraryCount", p.getZoneSize(ZoneType.Library));
        o.add("hand", cards(p.getHand(), true));
        o.add("battlefield", cards(p.getBattlefield(), false));
        o.add("graveyard", cards(p.getGraveyard(), false));
        o.add("exile", cards(p.getExile(), false));
        o.add("command", cards(p.getCommand(), false));

        JsonArray commanders = new JsonArray();
        List<CardView> cmds = p.getCommanders();
        if (cmds != null) {
            for (CardView c : cmds) {
                JsonObject co = new JsonObject();
                co.addProperty("id", c.getId());
                co.addProperty("name", c.getName());
                co.addProperty("casts", p.getCommanderCast(c));
                commanders.add(co);
            }
        }
        o.add("commanders", commanders);

        // Commander damage this player has taken, keyed by the dealing commander's card id.
        JsonObject dmg = new JsonObject();
        if (gv.getPlayers() != null) {
            for (PlayerView other : gv.getPlayers()) {
                List<CardView> oc = other.getCommanders();
                if (oc == null) {
                    continue;
                }
                for (CardView c : oc) {
                    int d = p.getCommanderDamage(c);
                    if (d > 0) {
                        dmg.addProperty(String.valueOf(c.getId()), d);
                    }
                }
            }
        }
        o.add("commanderDamage", dmg);
        return o;
    }

    /**
     * Why this player is out, or that they have won, as Forge recorded it:
     *   "lossReason": life | poison | commanderDamage | decking | conceded | effect | opponentWon | draw
     *   "lossSource": the card behind "effect" (it said "you lose the game") or "opponentWon" (it won the game for someone else)
     *   "won": true, with "winSource" when a card won the game rather than being the last player left.
     * Nothing is added while the player is still playing.
     */
    private void outcome(JsonObject o, PlayerView p, GameView gv) {
        forge.game.Game game = gv.getGame();
        forge.game.player.Player model = game == null ? null : game.getPlayer(p);
        forge.game.player.PlayerOutcome out = model == null ? null : model.getOutcome();
        if (out == null) {
            return;
        }
        if (out.lossState == null) {
            o.addProperty("won", true);
            if (out.altWinSourceName != null) {
                o.addProperty("winSource", out.altWinSourceName);
            }
            return;
        }
        o.addProperty("lossReason", switch (out.lossState) {
            case LifeReachedZero -> "life";
            case Poisoned -> "poison";
            case CommanderDamage -> "commanderDamage";
            case Milled -> "decking";
            case Conceded -> "conceded";
            case SpellEffect -> "effect";
            case OpponentWon -> "opponentWon";
            case IntentionalDraw -> "draw";
        });
        if (out.loseConditionSpell != null) {
            o.addProperty("lossSource", out.loseConditionSpell);
        }
    }

    /** Hidden zones list only the cards the local player may look at; the count is sent separately. */
    private JsonArray cards(Iterable<CardView> cards, boolean hiddenZone) {
        JsonArray a = new JsonArray();
        if (cards == null) {
            return a;
        }
        for (CardView c : cards) {
            if (c == null) {
                continue;
            }
            if (hiddenZone && !mayView.test(c)) {
                continue;
            }
            a.add(card(c));
        }
        return a;
    }

    JsonObject card(CardView c) {
        JsonObject o = new JsonObject();
        o.addProperty("id", c.getId());
        boolean visible = mayView.test(c) && !(c.isFaceDown() && !mayViewFaceDown(c));
        CardStateView s = c.getCurrentState();
        o.addProperty("faceDown", c.isFaceDown());
        if (visible && s != null) {
            o.addProperty("name", s.getName());
            o.addProperty("type", s.getType() == null ? "" : s.getType().toString());
            o.addProperty("cost", s.getManaCost() == null ? "" : s.getManaCost().toString());
            String text = c.getText();
            o.addProperty("text", text == null ? "" : text);
            if (c.getZone() == forge.game.zone.ZoneType.Command && (text == null || text.isBlank())) {
                marker(o, s.getName());
            }
            if (s.isCreature() || s.isVehicle()) {
                o.addProperty("power", s.getPower());
                o.addProperty("toughness", s.getToughness());
            }
            if (s.isPlaneswalker()) {
                o.addProperty("loyalty", s.getLoyalty());
            }
            o.addProperty("set", s.getSetCode());
            o.addProperty("colors", s.getColors() == null ? "" : s.getColors().toString());
            o.addProperty("land", s.isLand());
            o.addProperty("creature", s.isCreature());
        } else {
            o.addProperty("name", "Face-down card");
            o.addProperty("type", "");
            o.addProperty("cost", "");
            o.addProperty("text", "");
        }
        o.addProperty("zone", c.getZone() == null ? null : c.getZone().name());
        o.addProperty("controller", c.getController() == null ? null : c.getController().getId());
        o.addProperty("owner", c.getOwner() == null ? null : c.getOwner().getId());
        o.addProperty("tapped", c.isTapped());
        o.addProperty("sick", c.isSick());
        o.addProperty("token", c.isToken());
        o.addProperty("commander", c.isCommander());
        o.addProperty("attacking", c.isAttacking());
        o.addProperty("blocking", c.isBlocking());
        o.addProperty("damage", c.getDamage());
        o.add("counters", counters(c));
        GameEntityView att = c.getEntityAttachedTo();
        if (att instanceof CardView ac) {
            o.addProperty("attachedTo", ac.getId());
        } else if (att instanceof PlayerView ap) {
            o.addProperty("attachedToPlayer", ap.getId());
        }
        return o;
    }

    /**
     * Some cards keep count with a nameless-looking effect in the command zone: Approach of the Second Sun leaves
     * "ApproachingSuns" there each time it is cast. Give such a marker a name and a line of text a player can read.
     */
    private static void marker(JsonObject o, String name) {
        if (name == null || name.isEmpty() || name.contains(" ")) {
            return;
        }
        if (name.equals("ApproachingSuns")) {
            o.addProperty("name", "Approach of the Second Sun");
            o.addProperty("text", "You have cast Approach of the Second Sun this game. Cast it again from your hand to win.");
        } else {
            o.addProperty("name", name.replaceAll("(?<=[a-z])(?=[A-Z])", " "));
        }
        o.addProperty("type", "Reminder");
    }

    private boolean mayViewFaceDown(CardView c) {
        // A face-down permanent's real face is only known to players allowed to look at it;
        // mayView already covers that for the local player's own morphs and manifests.
        return c.getController() == null || mayView.test(c);
    }

    private JsonObject counters(GameEntityView e) {
        JsonObject o = new JsonObject();
        Multiset<CounterType> counters = e.getCounters();
        if (counters != null) {
            for (Multiset.Entry<CounterType> entry : counters.entrySet()) {
                o.addProperty(entry.getElement().getName(), entry.getCount());
            }
        }
        return o;
    }

    JsonObject stackItem(StackItemView si) {
        JsonObject o = new JsonObject();
        o.addProperty("id", si.getId());
        o.addProperty("text", BridgeGui.tidy(si.getText()));
        o.addProperty("source", si.getSourceCard() == null ? null : si.getSourceCard().getId());
        o.addProperty("sourceName", si.getSourceCard() == null ? null : si.getSourceCard().getName());
        o.addProperty("controller", si.getActivatingPlayer() == null ? null : si.getActivatingPlayer().getId());
        o.addProperty("ability", si.isAbility());
        JsonArray tc = new JsonArray();
        if (si.getTargetCards() != null) {
            for (CardView c : si.getTargetCards()) {
                tc.add(c.getId());
            }
        }
        o.add("targetCards", tc);
        JsonArray tp = new JsonArray();
        if (si.getTargetPlayers() != null) {
            for (PlayerView p : si.getTargetPlayers()) {
                tp.add(p.getId());
            }
        }
        o.add("targetPlayers", tp);
        return o;
    }

    private JsonArray combat(CombatView cv) {
        JsonArray a = new JsonArray();
        if (cv == null) {
            return a;
        }
        for (CardView attacker : cv.getAttackers()) {
            JsonObject o = new JsonObject();
            o.addProperty("attacker", attacker.getId());
            GameEntityView def = cv.getDefender(attacker);
            if (def instanceof PlayerView dp) {
                o.addProperty("defenderPlayer", dp.getId());
            } else if (def instanceof CardView dc) {
                o.addProperty("defenderCard", dc.getId());
            }
            JsonArray blockers = new JsonArray();
            // declared blockers, or while blocks are still being chosen, the planned ones
            FCollection<CardView> bl = cv.getBlockers(attacker);
            if (bl == null || bl.isEmpty()) {
                bl = cv.getPlannedBlockers(attacker);
            }
            if (bl != null) {
                for (CardView b : bl) {
                    blockers.add(b.getId());
                }
            }
            o.add("blockers", blockers);
            a.add(o);
        }
        return a;
    }
}
