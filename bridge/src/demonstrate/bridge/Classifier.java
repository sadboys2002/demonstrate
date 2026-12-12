package demonstrate.bridge;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.TreeSet;
import java.util.regex.Pattern;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;

import forge.card.CardRules;
import forge.card.ICardFace;
import forge.deck.CardPool;
import forge.deck.Deck;
import forge.deck.DeckSection;
import forge.item.PaperCard;

/**
 * Tags cards by the unusual ways they end or bend a game, read from Forge's own card scripts (and the oracle
 * text where the script has no single marker). One place for it, so the test runner's summary and, later,
 * the lobby's deck filters agree.
 *
 *   alt-win             the card can win the game, or make another player lose it (WinsGame; LosesGame not aimed at you)
 *   self-loss           the card can make its own controller lose (LosesGame, Defined$ You)
 *   cant-lose           you can't lose the game (replacement of GameLoss, for you or for everyone)
 *   opponents-cant-win  opponents can't win the game (replacement of GameWin, for opponents or for everyone)
 *   cant-win            you can't win the game (Abyssal Persecutor)
 *   opponents-cant-lose opponents can't lose the game
 *   poison              gives poison counters: infect, toxic, poisonous, or says "poison counter"; in a deck that
 *                       has such a card, the cards that proliferate as well (they add to the poison already given)
 *   energy              makes or spends {E}
 *   mana-doesnt-empty   unspent mana stays, or changes instead of being lost (UnspentMana, LoseMana, PersistentMana)
 *   infinite-combo      the deck holds every card of a known infinite combo this card is part of
 *                       (bridge/data/combos.txt, from Commander Spellbook; see bridge/fetch_combos.py)
 */
final class Classifier {
    static final List<String> TAGS = List.of("alt-win", "self-loss", "cant-lose", "opponents-cant-win", "cant-win",
            "opponents-cant-lose", "poison", "energy", "mana-doesnt-empty", "infinite-combo");

    private static final Pattern POISON = Pattern.compile("poison counter|\\bpoisonous\\b|\\binfect\\b|\\btoxic \\d");
    private static final Pattern VALID_PLAYER = Pattern.compile("ValidPlayer\\$ ([A-Za-z]+)");

    /** Known combos, each a set of lower-case card names; indexed by every card in them. */
    private static Map<String, List<Set<String>>> combos = new HashMap<>();

    private Classifier() {
    }

    /** One combo per line, card names joined by " + "; "#" starts a comment. A missing file means no combo tags. */
    static void loadCombos(File file) {
        Map<String, List<Set<String>>> index = new HashMap<>();
        try {
            for (String line : Files.readAllLines(file.toPath(), StandardCharsets.UTF_8)) {
                int hash = line.indexOf('#');
                String text = (hash < 0 ? line : line.substring(0, hash)).trim();
                if (text.isEmpty()) {
                    continue;
                }
                Set<String> cards = new LinkedHashSet<>();
                for (String name : text.split(" \\+ ")) {
                    cards.add(key(name));
                }
                for (String c : cards) {
                    index.computeIfAbsent(c, k -> new ArrayList<>()).add(cards);
                }
            }
        } catch (IOException ex) {
            System.err.println("[bridge] no combo list at " + file + ": infinite-combo tags are off");
        }
        combos = index;
    }

    /** Double-faced and split cards are listed by their front face in decks and in the combo list alike. */
    private static String key(String name) {
        int slash = name.indexOf(" // ");
        return (slash < 0 ? name : name.substring(0, slash)).trim().toLowerCase(Locale.ROOT);
    }

    /** The tags a card has on its own, whatever deck it is in. */
    static Set<String> tags(CardRules rules) {
        Set<String> tags = new TreeSet<>();
        if (rules == null) {
            return tags;
        }
        for (ICardFace face : rules.getAllFaces()) {
            if (face == null) {
                continue;
            }
            List<String> lines = new ArrayList<>();
            face.getAbilities().forEach(lines::add);
            face.getTriggers().forEach(lines::add);
            face.getStaticAbilities().forEach(lines::add);
            face.getReplacements().forEach(lines::add);
            face.getVariables().forEach(v -> lines.add(v.getValue()));
            boolean infect = false;
            for (String k : face.getKeywords()) {
                infect |= k.startsWith("Infect") || k.startsWith("Toxic") || k.startsWith("Poisonous");
            }
            for (String line : lines) {
                script(line, tags);
            }
            // without reminder text: Mindcrank only mentions infect in a reminder
            String oracle = face.getOracleText() == null ? "" : face.getOracleText().replaceAll("\\([^)]*\\)", "");
            if (infect || POISON.matcher(oracle.toLowerCase(Locale.ROOT)).find()) {
                tags.add("poison");
            }
            if (oracle.contains("{E}")) {
                tags.add("energy");
            }
        }
        return tags;
    }

    /** The card proliferates: an ability of its script does, or its text says so outside a reminder. */
    static boolean proliferates(CardRules rules) {
        if (rules == null) {
            return false;
        }
        for (ICardFace face : rules.getAllFaces()) {
            if (face == null) {
                continue;
            }
            String oracle = face.getOracleText() == null ? "" : face.getOracleText().replaceAll("\\([^)]*\\)", "");
            if (oracle.toLowerCase(Locale.ROOT).contains("proliferate")) {
                return true;
            }
        }
        return false;
    }

    private static void script(String line, Set<String> tags) {
        if (line.contains("$ WinsGame")) {
            tags.add("alt-win");
        }
        if (line.contains("$ LosesGame")) {
            boolean self = line.contains("Defined$ You") && !line.contains("ValidTgts$");
            tags.add(self ? "self-loss" : "alt-win");
        }
        if (line.contains("Layer$ CantHappen")) {
            java.util.regex.Matcher m = VALID_PLAYER.matcher(line);
            String who = m.find() ? m.group(1) : "Player";
            boolean you = !who.startsWith("Opp");
            boolean opponents = !who.equals("You");
            // "Players can't lose the game or win the game this turn" (Everybody Lives!) is all four at once
            if (line.contains("Event$ GameLoss")) {
                if (you) tags.add("cant-lose");
                if (opponents) tags.add("opponents-cant-lose");
            }
            if (line.contains("Event$ GameWin")) {
                if (opponents) tags.add("opponents-cant-win");
                if (you) tags.add("cant-win");
            }
        }
        if (line.contains("CounterType$ POISON") || line.contains("$ Poison")) {
            tags.add("poison");
        }
        if (line.contains("CounterType$ ENERGY") || line.contains("PayEnergy<")) {
            tags.add("energy");
        }
        if (line.contains("Mode$ UnspentMana") || line.contains("Event$ LoseMana") || line.contains("PersistentMana")) {
            tags.add("mana-doesnt-empty");
        }
    }

    /**
     * {"name", "commanders":[...], "cards": N, "tags": {tag: [card, ...]}, "combos": [[card, card], ...]}
     * "cards" counts what Forge could read, so a list with a name Forge does not know comes out short of 100.
     */
    static JsonObject deck(Deck deck) {
        Map<String, Set<String>> byCard = new LinkedHashMap<>();
        Map<String, String> names = new HashMap<>(); // lower-case front-face name -> name as printed
        int count = 0;
        for (DeckSection section : List.of(DeckSection.Commander, DeckSection.Main)) {
            CardPool pool = deck.get(section);
            if (pool == null) {
                continue;
            }
            for (Map.Entry<PaperCard, Integer> e : pool) {
                count += e.getValue();
                String name = e.getKey().getName();
                names.put(key(name), name);
                byCard.computeIfAbsent(name, n -> new TreeSet<>()).addAll(tags(e.getKey().getRules()));
            }
        }

        // proliferate is poison in a deck that gives poison counters, and only there (Atraxa's planeswalkers)
        if (byCard.values().stream().anyMatch(t -> t.contains("poison"))) {
            for (DeckSection section : List.of(DeckSection.Commander, DeckSection.Main)) {
                CardPool pool = deck.get(section);
                if (pool == null) {
                    continue;
                }
                for (Map.Entry<PaperCard, Integer> e : pool) {
                    if (proliferates(e.getKey().getRules())) {
                        byCard.get(e.getKey().getName()).add("poison");
                    }
                }
            }
        }

        // a combo counts when the deck holds all of it
        Set<Set<String>> complete = new LinkedHashSet<>();
        for (String card : names.keySet()) {
            for (Set<String> combo : combos.getOrDefault(card, List.of())) {
                if (names.keySet().containsAll(combo)) {
                    complete.add(combo);
                }
            }
        }
        JsonArray comboList = new JsonArray();
        for (Set<String> combo : complete) {
            JsonArray a = new JsonArray();
            for (String c : combo) {
                a.add(names.get(c));
                byCard.get(names.get(c)).add("infinite-combo");
            }
            comboList.add(a);
        }

        Map<String, JsonArray> byTag = new TreeMap<>();
        for (Map.Entry<String, Set<String>> e : byCard.entrySet()) {
            for (String tag : e.getValue()) {
                byTag.computeIfAbsent(tag, t -> new JsonArray()).add(e.getKey());
            }
        }
        JsonObject tags = new JsonObject();
        for (String tag : TAGS) {
            if (byTag.containsKey(tag)) {
                tags.add(tag, byTag.get(tag));
            }
        }

        JsonObject o = new JsonObject();
        o.addProperty("name", deck.getName());
        JsonArray commanders = new JsonArray();
        for (PaperCard c : deck.getCommanders()) {
            commanders.add(c.getName());
        }
        o.add("commanders", commanders);
        o.addProperty("cards", count);
        o.add("tags", tags);
        o.add("combos", comboList);
        return o;
    }
}
