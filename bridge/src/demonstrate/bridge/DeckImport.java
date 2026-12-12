package demonstrate.bridge;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.text.Normalizer;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;

import forge.StaticData;
import forge.card.CardAiHints;
import forge.card.CardDb;
import forge.card.CardRules;
import forge.card.ColorSet;
import forge.card.ICardFace;
import forge.deck.CardPool;
import forge.deck.Deck;
import forge.deck.DeckFormat;
import forge.deck.DeckRecognizer;
import forge.deck.DeckSection;
import forge.deck.io.DeckSerializer;
import forge.game.GameFormat;
import forge.item.PaperCard;
import forge.localinstance.properties.ForgeConstants;
import forge.model.FModel;

/**
 * Deck import: reads a pasted or opened decklist, works out the commander, checks the deck and saves it as a .dck
 * in Forge's own Commander deck folder (engine/user/decks/commander: git-ignored, untouched by rebuilds, and where
 * Forge's own deck editor would look).
 *
 * Each card line is read by Forge's DeckRecognizer (counts, "1x", set codes, collector numbers, split names, the
 * XMage "SB:"/"CM:" prefixes). This class reads what lies around the card lines: section headings (Arena's
 * "Commander"/"Deck", MTGO's "Sideboard", Moxfield's and Archidekt's categories, a .dck's [Commander]/[Main]),
 * commander markers (Archidekt's [Commander{top}], "*CMDR*", Deckstats' "#!Commander"), foil and etched markers,
 * and MTGO's commander after a blank line. A line Forge cannot read is tried again by its name alone, so a printing
 * Forge does not know (a brand-new set code) still finds the card.
 *
 *   {"t":"importCheck","id":N,"text":"...","name":"...","commanders":["..."]}  -> {"t":"deckCheck","id":N,...}
 *   {"t":"importSave","text":"...","name":"...","commanders":[...],"replace":bool} -> {"t":"deckSaved",...} + {"t":"myDecks",...}
 *   {"t":"myDecks"}                         -> {"t":"myDecks","decks":[...]}   (the folder read again)
 *   {"t":"deckView","id":N,"path":"..."}    -> {"t":"deckCheck","id":N,...}   (a saved deck's list and checks)
 *   {"t":"deckRename","path":"...","name":"..."} -> {"t":"deckSaved",...} + {"t":"myDecks",...}
 * Deleting is the app's: it moves the file to the Trash and asks for "myDecks".
 */
final class DeckImport {
    private DeckImport() {
    }

    /** Where imported decks live. DEMONSTRATE_MY_DECKS puts them elsewhere (the tests use a folder of their own). */
    static File dir() {
        String other = System.getenv("DEMONSTRATE_MY_DECKS");
        return other != null && !other.isBlank() ? new File(other) : new File(ForgeConstants.DECK_COMMANDER_DIR);
    }

    /** What the deck check says about the lists Forge reads its rules from. */
    static final String FORGE_LISTS = "as of Forge's list (its build of Dec 6 2026)";

    enum Sec { COMMANDER, MAIN, SIDE, COMPANION, SKIP }

    static final class Entry {
        String name;          // the card's name in Forge, or the name as written when Forge does not know it
        int count;
        PaperCard card;       // null: unknown
        Sec sec;
        int block;            // blank-line separated block the line was in
        boolean marked;       // carried a commander marker of its own
        String unknownSet;    // a set code Forge did not know; the card was found by its name
    }

    static final class Parsed {
        String name;
        boolean sectionHeadings;   // the list named its sections: no guessing from blank lines
        boolean commanderFromList; // the list itself said which card is the commander
        final List<Entry> entries = new ArrayList<>();
        final List<String> ignored = new ArrayList<>();
        int blocks;
    }

    // ---------------------------------------------------------------------------------------------- reading

    private static final Pattern FOIL = Pattern.compile("\\s*(\\*[FE]\\*|\\(F\\)|\\*(foil|etched)\\*|\\((foil|etched)\\)|\\[(foil|etched)\\])\\s*", Pattern.CASE_INSENSITIVE);
    private static final Pattern CMDR_MARK = Pattern.compile("\\s*(\\*CMDR\\*|\\*commander\\*|\\(commander\\)|#!commander)\\s*", Pattern.CASE_INSENSITIVE);
    private static final Pattern ARCHIDEKT_TAG = Pattern.compile("\\s*\\^[^^]*\\^\\s*$");
    private static final Pattern TRAILING_BRACKET = Pattern.compile("\\s*\\[([^\\]]*)\\]\\s*$");
    private static final Pattern SET_CODE = Pattern.compile("[A-Za-z0-9_]{2,7}");
    private static final Pattern HEADING = Pattern.compile("^[\\[/#*\\s=-]*([A-Za-z][A-Za-z '&-]*?)\\s*(\\(\\d+\\))?\\s*[:\\]]?\\s*(\\(\\d+\\))?\\s*$");
    private static final Pattern NAME_LINE = Pattern.compile("^(?:(?:name|deck ?name|title)\\s*[:=]|name\\s)\\s*(.+)$", Pattern.CASE_INSENSITIVE);
    /** A heading that says it is one: a count in brackets or a colon after it ("Creatures (30)", "Ramp:"). */
    private static final Pattern MARKED_HEADING = Pattern.compile(".*(\\(\\d+\\)|:)\\s*$");
    private static final Pattern COUNTED = Pattern.compile("^(?:(SB|CM|MB)\\s*:\\s*)?(\\d{1,3})\\s*[xX]?\\s+(.+)$");
    private static final Pattern PREFIX = Pattern.compile("^(SB|CM|MB)\\s*:\\s*(.+)$");
    private static final Pattern LOWER_SET = Pattern.compile("\\(([A-Za-z0-9_]{2,7})\\)");
    private static final Pattern SET_TAIL = Pattern.compile("\\s*[(\\[{|<].*$");
    private static final Pattern BARE_SET_TAIL = Pattern.compile("\\s+[A-Za-z0-9]{2,6}\\s+[0-9A-Za-z★*-]+$");

    static Parsed parse(String text) {
        Parsed p = new Parsed();
        DeckRecognizer recognizer = new DeckRecognizer();
        Sec sec = Sec.MAIN;
        int block = 0;
        boolean blockHasCards = false;
        for (String raw : text.replace("\r", "\n").split("\n")) {
            String line = raw.replace('\u2019', '\'').replace('\u00A0', ' ').trim();
            if (line.isEmpty()) {
                if (blockHasCards) {
                    block++;
                    blockHasCards = false;
                }
                continue;
            }
            if (line.startsWith("//") || line.startsWith("#") && !line.toLowerCase(Locale.ROOT).contains("#!commander")) {
                Sec h = heading(line.replaceFirst("^[/#]+", ""));
                if (h != null) {
                    sec = h;
                    p.sectionHeadings = true;
                }
                continue; // a comment, or a heading written as one
            }
            Matcher nm = NAME_LINE.matcher(line);
            if (nm.matches()) {
                p.name = nm.group(1).trim();
                continue;
            }
            if (line.matches("(?i)\\[metadata\\]|about|[a-z]+=.*")) {
                continue; // a .dck's header and its other keys, Arena's "About"
            }
            if (line.startsWith("- ") || line.startsWith("* ")) {
                line = line.substring(2).trim();
            }

            // markers that are not part of the card's name
            boolean marked = false;
            Sec lineSec = null;
            Matcher cm = CMDR_MARK.matcher(line);
            if (cm.find()) {
                marked = true;
                line = cm.replaceAll(" ").trim();
            }
            line = ARCHIDEKT_TAG.matcher(line).replaceAll("");
            Matcher br = TRAILING_BRACKET.matcher(line);
            if (br.find() && startsWithCount(line)) {
                String tag = br.group(1);
                String lower = tag.toLowerCase(Locale.ROOT);
                if (lower.contains("commander")) {
                    marked = true;
                    line = line.substring(0, br.start()).trim();
                } else if (lower.contains("maybeboard") || lower.contains("nodeck") || lower.contains("considering")) {
                    lineSec = Sec.SKIP;
                    line = line.substring(0, br.start()).trim();
                } else if (lower.contains("sideboard")) {
                    lineSec = Sec.SIDE;
                    line = line.substring(0, br.start()).trim();
                } else if (lower.contains("companion")) {
                    lineSec = Sec.COMPANION;
                    line = line.substring(0, br.start()).trim();
                } else if (!SET_CODE.matcher(tag).matches()) {
                    line = line.substring(0, br.start()).trim(); // a category ("Ramp", "Land,Removal{top}")
                }
            }
            line = FOIL.matcher(line).replaceAll(" ").trim();
            // Archidekt writes set codes in lower case ("(c21)"); Forge looks them up in upper case
            line = LOWER_SET.matcher(line).replaceAll(mr -> "(" + mr.group(1).toUpperCase(Locale.ROOT) + ")");

            if (!startsWithCount(line) && !PREFIX.matcher(line).matches()) {
                Sec h = heading(line);
                if (h != null || isHeadingShape(line) && lookup(line) == null) {
                    if (h != null) {
                        sec = h;
                        p.sectionHeadings = true;
                    } else {
                        if (sec == Sec.COMMANDER || sec == Sec.COMPANION) {
                            sec = Sec.MAIN; // a category heading ("Creatures (30)") after the commander
                        }
                        if (!MARKED_HEADING.matcher(line).matches()) {
                            p.ignored.add(raw.trim()); // a bare word or two: a category, or a misspelt card without a count
                        }
                    }
                    continue;
                }
            }

            Entry e = card(recognizer, line);
            if (e == null) {
                p.ignored.add(raw.trim());
                continue;
            }
            e.block = block;
            e.marked = marked;
            e.sec = lineSec != null ? lineSec : e.sec != null ? e.sec : sec;
            if (marked) {
                e.sec = Sec.COMMANDER;
            }
            p.entries.add(e);
            blockHasCards = true;
        }
        p.blocks = blockHasCards ? block + 1 : block;
        placeCommanders(p);
        return p;
    }

    private static boolean startsWithCount(String line) {
        return COUNTED.matcher(line).matches();
    }

    private static boolean isHeadingShape(String line) {
        return HEADING.matcher(line).matches();
    }

    /** A section heading, or null. Categories that are not sections ("Ramp", "Creatures") are not headings here. */
    static Sec heading(String line) {
        Matcher m = HEADING.matcher(line.trim());
        if (!m.matches()) {
            return null;
        }
        String w = m.group(1).trim().toLowerCase(Locale.ROOT);
        return switch (w) {
            case "commander", "commanders", "command zone", "cmdr", "commander zone" -> Sec.COMMANDER;
            case "deck", "main", "mainboard", "main deck", "maindeck", "library", "cards" -> Sec.MAIN;
            case "sideboard", "side", "sb", "side board" -> Sec.SIDE;
            case "companion", "companions" -> Sec.COMPANION;
            case "maybeboard", "maybe", "maybe board", "considering", "tokens", "token", "wishlist", "acquireboard",
                 "attractions", "stickers" -> Sec.SKIP;
            default -> null;
        };
    }

    /** One card line: Forge's recognizer first, then the name alone. Null when the line is not a card at all. */
    private static Entry card(DeckRecognizer recognizer, String line) {
        Entry e = new Entry();
        DeckRecognizer.Token t = recognizer.recognizeLine(line, DeckSection.Main);
        if (t != null && t.isCardToken() && t.getCard() != null) {
            e.card = t.getCard();
            e.name = e.card.getName();
            e.count = Math.max(1, t.getQuantity());
            DeckSection s = t.getTokenSection();
            e.sec = s == DeckSection.Commander ? Sec.COMMANDER : s == DeckSection.Sideboard ? Sec.SIDE : null;
            if (s == DeckSection.Commander) {
                e.marked = true;
            }
            return e;
        }
        // Forge could not read it: a set code it does not know, a count of 100 or more, a name only a face carries
        String rest = line;
        Matcher pm = PREFIX.matcher(rest);
        String prefix = null;
        if (pm.matches()) {
            prefix = pm.group(1).toUpperCase(Locale.ROOT);
            rest = pm.group(2);
        }
        Matcher cm = COUNTED.matcher(rest);
        boolean counted = cm.matches();
        e.count = counted ? Integer.parseInt(cm.group(2)) : 1;
        String written = counted ? cm.group(3).trim() : rest.trim();
        String name = SET_TAIL.matcher(written).replaceAll("").trim();
        String rules = lookup(name);
        if (rules == null) {
            String shorter = BARE_SET_TAIL.matcher(name).replaceAll("").trim(); // "Sol Ring C21 263"
            rules = lookup(shorter);
            if (rules != null) {
                name = shorter;
            }
        }
        if (prefix != null) {
            e.sec = prefix.equals("CM") ? Sec.COMMANDER : prefix.equals("SB") ? Sec.SIDE : null;
            e.marked = prefix.equals("CM");
        }
        if (rules == null) {
            if (!counted && prefix == null) {
                return null; // text that is not a card line
            }
            e.name = name;
            return e;
        }
        e.card = StaticData.instance().getCommonCards().getCard(rules);
        if (e.card == null) {
            e.name = name;
            return e;
        }
        e.name = e.card.getName();
        if (!written.equals(name)) {
            Matcher set = Pattern.compile("[(\\[{]\\s*([A-Za-z0-9_]{2,7})\\s*[)\\]}]").matcher(written);
            if (set.find() && StaticData.instance().getEditions().get(set.group(1).toUpperCase(Locale.ROOT)) == null) {
                e.unknownSet = set.group(1).toUpperCase(Locale.ROOT);
            }
        }
        return e;
    }

    /**
     * Which cards are the commanders when the list does not say outright: MTGO and some Moxfield exports put the
     * commander in its own block after (or before) a blank line, or in the sideboard. A companion in the sideboard
     * or the commander block is the companion. Other sideboard cards are left out.
     */
    private static void placeCommanders(Parsed p) {
        for (Entry e : p.entries) {
            if (e.sec == Sec.SIDE && e.card != null && isCompanion(e.card.getRules()) && !e.marked) {
                e.sec = Sec.COMPANION;
            }
        }
        if (p.entries.stream().anyMatch(e -> e.sec == Sec.COMMANDER)) {
            p.commanderFromList = true;
            for (Entry e : p.entries) {
                // a companion listed beside the commander in a "Commander" section that cannot lead the deck
                if (e.sec == Sec.COMMANDER && !e.marked && e.card != null && !e.card.getRules().canBeCommander()
                        && isCompanion(e.card.getRules())) {
                    e.sec = Sec.COMPANION;
                }
            }
            return;
        }
        // the sideboard holds the commander (MTGO)
        List<Entry> side = p.entries.stream().filter(e -> e.sec == Sec.SIDE && e.card != null).toList();
        List<Entry> sideCommanders = side.stream().filter(e -> e.card.getRules().canBeCommander()).toList();
        if (!sideCommanders.isEmpty() && sideCommanders.stream().mapToInt(e -> e.count).sum() <= 2) {
            sideCommanders.forEach(e -> e.sec = Sec.COMMANDER);
            p.commanderFromList = true;
            return;
        }
        // a small block of commanders on its own, after or before the rest
        if (!p.sectionHeadings && p.blocks >= 2) {
            for (int b : new int[] {p.blocks - 1, 0}) {
                List<Entry> inBlock = p.entries.stream().filter(e -> e.block == b && e.sec == Sec.MAIN).toList();
                int cards = inBlock.stream().mapToInt(e -> e.count).sum();
                long others = p.entries.stream().filter(e -> e.block != b).mapToInt(e -> e.count).sum();
                if (inBlock.isEmpty() || cards > 3 || others < cards * 10
                        || !inBlock.stream().allMatch(e -> e.card != null && (e.card.getRules().canBeCommander() || isCompanion(e.card.getRules())))
                        || inBlock.stream().noneMatch(e -> e.card.getRules().canBeCommander())) {
                    continue;
                }
                for (Entry e : inBlock) {
                    e.sec = e.card.getRules().canBeCommander() ? Sec.COMMANDER : Sec.COMPANION;
                }
                p.commanderFromList = true;
                return;
            }
        }
    }

    static boolean isCompanion(CardRules rules) {
        return rules.hasStartOfKeyword("Companion");
    }

    // ---------------------------------------------------------------------------------------------- names

    /** Lower-case, accent-free name -> the card's name in Forge; also faces ("Fire", "Tibalt, Cosmic Impostor"). */
    private static volatile Map<String, String> names;

    private static String fold(String s) {
        String n = Normalizer.normalize(s, Normalizer.Form.NFD).replaceAll("\\p{M}", "");
        return n.toLowerCase(Locale.ROOT).replace('’', '\'').replaceAll("\\s*//?\\s*", " // ").replaceAll("\\s+", " ").trim();
    }

    private static Map<String, String> names() {
        Map<String, String> m = names;
        if (m != null) {
            return m;
        }
        m = new HashMap<>();
        CardDb db = StaticData.instance().getCommonCards();
        for (PaperCard pc : db.getUniqueCards()) {
            CardRules r = pc.getRules();
            String name = r.getName();
            m.put(fold(name), name);
            for (ICardFace face : new ICardFace[] {r.getMainPart(), r.getOtherPart()}) {
                if (face != null) {
                    m.putIfAbsent(fold(face.getName()), name);
                }
            }
        }
        names = m;
        return m;
    }

    /** The card's name in Forge for a name as written (any case, accents or not, either face, "A/B" or "A // B"). */
    static String lookup(String written) {
        if (written == null || written.isBlank()) {
            return null;
        }
        CardDb db = StaticData.instance().getCommonCards();
        CardRules r = db.getRules(written.trim(), true);
        if (r != null) {
            return r.getName();
        }
        String folded = fold(written);
        String name = names().get(folded);
        if (name == null && folded.contains(" // ")) {
            for (String side : folded.split(" // ")) {
                name = names().get(side.trim());
                if (name != null) {
                    break;
                }
            }
        }
        return name;
    }

    /** Up to three names close to one Forge does not know. */
    static List<String> suggest(String written) {
        String u = fold(written);
        int limit = Math.max(2, u.length() / 4);
        TreeMap<Integer, Set<String>> byDistance = new TreeMap<>();
        List<String> prefix = new ArrayList<>();
        for (Map.Entry<String, String> e : names().entrySet()) {
            String k = e.getKey();
            if (Math.abs(k.length() - u.length()) <= limit) {
                int d = distance(u, k, limit);
                if (d <= limit) {
                    byDistance.computeIfAbsent(d, x -> new LinkedHashSet<>()).add(e.getValue());
                }
            }
            if (u.length() >= 4 && (k.startsWith(u + " ") || k.startsWith(u + ",")) && prefix.size() < 3) {
                prefix.add(e.getValue());
            }
        }
        LinkedHashSet<String> out = new LinkedHashSet<>();
        byDistance.values().forEach(out::addAll);
        prefix.stream().sorted().forEach(out::add);
        return out.stream().limit(3).toList();
    }

    /** Edit distance, giving up (returning limit + 1) once it cannot come in under the limit. */
    private static int distance(String a, String b, int limit) {
        int[] prev = new int[b.length() + 1];
        int[] cur = new int[b.length() + 1];
        for (int j = 0; j <= b.length(); j++) {
            prev[j] = j;
        }
        for (int i = 1; i <= a.length(); i++) {
            cur[0] = i;
            int rowMin = cur[0];
            for (int j = 1; j <= b.length(); j++) {
                int c = a.charAt(i - 1) == b.charAt(j - 1) ? 0 : 1;
                cur[j] = Math.min(Math.min(cur[j - 1] + 1, prev[j] + 1), prev[j - 1] + c);
                rowMin = Math.min(rowMin, cur[j]);
            }
            if (rowMin > limit) {
                return limit + 1;
            }
            int[] t = prev;
            prev = cur;
            cur = t;
        }
        return prev[b.length()];
    }

    // ---------------------------------------------------------------------------------------------- the deck

    /** The commanders as the list or the user gave them; the rest of the Main cards stay in the deck. */
    static Deck build(Parsed p, String name, List<String> chosen) {
        Deck deck = new Deck(name);
        CardPool commanders = deck.getOrCreate(DeckSection.Commander);
        CardPool main = deck.getMain();
        CardPool side = deck.getOrCreate(DeckSection.Sideboard);
        List<String> pick = new ArrayList<>(p.commanderFromList || chosen == null ? List.of() : chosen);
        for (Entry e : p.entries) {
            if (e.card == null) {
                continue;
            }
            int n = e.count;
            switch (e.sec) {
                case COMMANDER -> commanders.add(e.card, n);
                case COMPANION -> side.add(e.card, n);
                case MAIN -> {
                    if (pick.remove(e.name)) {
                        commanders.add(e.card, 1);
                        n--;
                    }
                    if (n > 0) {
                        main.add(e.card, n);
                    }
                }
                default -> { }
            }
        }
        return deck;
    }

    /** The name a list suggests: its own, or its commanders'. */
    static String suggestedName(Parsed p, Deck deck) {
        if (p.name != null && !p.name.isBlank()) {
            return p.name;
        }
        List<String> c = deck.getCommanders().stream().map(PaperCard::getName).toList();
        if (!c.isEmpty()) {
            return String.join(" & ", c.stream().map(n -> n.split(",")[0].split(" // ")[0]).toList());
        }
        return "Imported deck";
    }

    // ---------------------------------------------------------------------------------------------- checks

    private static Set<String> gameChangers;

    private static Set<String> gameChangers() {
        if (gameChangers == null) {
            Set<String> s = new LinkedHashSet<>();
            try {
                for (String l : Files.readAllLines(new File(ForgeConstants.COMMANDER_BRACKET_GAMECHANGERS_FILE).toPath(), StandardCharsets.UTF_8)) {
                    l = l.trim();
                    if (!l.isEmpty() && !l.startsWith("#")) {
                        s.add(l);
                    }
                }
            } catch (IOException ex) {
                System.err.println("[bridge] could not read the Game Changers list: " + ex);
            }
            gameChangers = s;
        }
        return gameChangers;
    }

    private static JsonObject check(String kind, String text, List<String> cards) {
        JsonObject o = new JsonObject();
        o.addProperty("kind", kind);
        o.addProperty("text", text);
        JsonArray a = new JsonArray();
        cards.forEach(a::add);
        o.add("cards", a);
        return o;
    }

    private static String cards(int n) {
        return n == 1 ? "1 card" : n + " cards";
    }

    /** A card with its count when there is more than one. */
    private static String counted(String name, int n) {
        return n > 1 ? n + " " + name : name;
    }

    /**
     * The deck's list and its checks. p is the parsed list (null for a saved deck): it adds the names Forge does not
     * know, the lines that were not cards, and the commander candidates when the list did not say.
     */
    static JsonObject report(Deck deck, Parsed p) {
        JsonObject o = new JsonObject();
        o.addProperty("t", "deckCheck");
        JsonArray errors = new JsonArray();
        JsonArray warnings = new JsonArray();
        JsonArray info = new JsonArray();

        List<PaperCard> commanders = deck.getCommanders();
        CardPool main = deck.getMain();
        CardPool side = deck.get(DeckSection.Sideboard);
        if (side != null && side.isEmpty()) {
            side = null;
        }

        // ---- errors: names Forge does not know, no commander
        if (p != null) {
            List<Entry> unknown = p.entries.stream().filter(e -> e.card == null && e.sec != Sec.SKIP).toList();
            if (!unknown.isEmpty()) {
                int n = unknown.stream().mapToInt(e -> e.count).sum();
                JsonObject u = check("unknown", "Forge doesn't know " + (n == 1 ? "this card" : "these " + n + " cards")
                        + ". Newer cards than Forge's card database (its build of Dec 6 2026) are the likely reason; "
                        + "otherwise check the spelling.", unknown.stream().map(e -> counted(e.name, e.count)).toList());
                JsonObject suggestions = new JsonObject();
                for (Entry e : unknown) {
                    JsonArray s = new JsonArray();
                    suggest(e.name).forEach(s::add);
                    suggestions.add(counted(e.name, e.count), s);
                }
                u.add("suggestions", suggestions);
                errors.add(u);
            }
        }
        if (commanders.isEmpty()) {
            errors.add(check("commander", "No commander. "
                    + (p != null && !p.commanderFromList ? "The list doesn't say which card leads the deck: pick one." : ""), List.of()));
        } else {
            List<String> notCommanders = commanders.stream().filter(c -> !c.getRules().canBeCommander()).map(PaperCard::getName).toList();
            if (!notCommanders.isEmpty()) {
                errors.add(check("commander", "Can't be a commander (not a legendary creature, and no \"can be your commander\").", notCommanders));
            }
            if (commanders.size() == 2 && notCommanders.isEmpty()
                    && !commanders.get(0).getRules().canBePartnerCommanders(commanders.get(1).getRules())) {
                warnings.add(check("partners", "These two can't be commanders together: neither Partner, \"Partner with\", "
                        + "Friends forever, a Background nor Doctor's companion pairs them.", commanders.stream().map(PaperCard::getName).toList()));
            } else if (commanders.size() > 2) {
                warnings.add(check("partners", "More than two commanders.", commanders.stream().map(PaperCard::getName).toList()));
            }
        }

        // ---- warnings
        int count = main.countAll() + commanders.size();
        if (count != 100) {
            warnings.add(check("count", cards(count) + " with the commander" + (commanders.size() > 1 ? "s" : "")
                    + ", not 100." + (side != null && !side.isEmpty() ? " (The companion isn't counted.)" : ""), List.of()));
        }

        Map<String, Integer> byName = new TreeMap<>();
        Map<String, PaperCard> any = new HashMap<>();
        for (DeckSection s : List.of(DeckSection.Commander, DeckSection.Main)) {
            CardPool pool = deck.get(s);
            if (pool == null) {
                continue;
            }
            for (Map.Entry<PaperCard, Integer> e : pool) {
                byName.merge(e.getKey().getName(), e.getValue(), Integer::sum);
                any.putIfAbsent(e.getKey().getName(), e.getKey());
            }
        }
        List<String> duplicates = new ArrayList<>();
        for (Map.Entry<String, Integer> e : byName.entrySet()) {
            PaperCard pc = any.get(e.getKey());
            if (e.getValue() <= 1 || DeckFormat.canHaveAnyNumberOf(pc)) {
                continue;
            }
            Integer limit = DeckFormat.canHaveSpecificNumberInDeck(pc);
            if (limit != null && e.getValue() <= limit) {
                continue;
            }
            duplicates.add(e.getValue() + " " + e.getKey());
        }
        if (!duplicates.isEmpty()) {
            warnings.add(check("singleton", "More than one copy (Commander allows one, except basic lands and \"any number\" cards).", duplicates));
        }

        List<PaperCard> everything = new ArrayList<>(any.values());
        if (side != null) {
            side.forEach(e -> everything.add(e.getKey()));
        }
        everything.sort(Comparator.comparing(PaperCard::getName));
        if (!commanders.isEmpty()) {
            byte identity = 0;
            for (PaperCard c : commanders) {
                identity |= c.getRules().getColorIdentity().getColor();
            }
            final byte id = identity;
            List<String> outside = everything.stream()
                    .filter(c -> !commanders.contains(c) && !c.getRules().getColorIdentity().hasNoColorsExcept(id))
                    .map(c -> c.getName() + " (" + c.getRules().getColorIdentity() + ")").distinct().toList();
            if (!outside.isEmpty()) {
                warnings.add(check("identity", "Outside the commander's color identity (" + ColorSet.fromMask(id) + ").", outside));
            }
        }

        GameFormat format = FModel.getFormats().get("Commander");
        if (format != null) {
            List<String> banned = everything.stream().map(PaperCard::getName).distinct()
                    .filter(n -> format.getBannedCardNames().contains(n)).toList();
            if (!banned.isEmpty()) {
                warnings.add(check("banned", "Banned in Commander, " + FORGE_LISTS + ".", banned));
            }
            List<String> bannedAsCommander = commanders.stream().map(PaperCard::getName)
                    .filter(n -> format.getBannedAsCommanderCardNames().contains(n)).toList();
            if (!bannedAsCommander.isEmpty()) {
                warnings.add(check("banned", "Banned as a commander, " + FORGE_LISTS + ".", bannedAsCommander));
            }
        }

        List<String> changers = everything.stream().map(PaperCard::getName).distinct().filter(gameChangers()::contains).toList();
        if (!changers.isEmpty()) {
            warnings.add(check("gameChangers", changers.size() + " Game Changer" + (changers.size() == 1 ? "" : "s") + ", " + FORGE_LISTS
                    + ". Brackets 1 and 2 allow none, bracket 3 up to three.", changers));
        }

        // ---- information
        List<String> aiBad = everything.stream().filter(c -> CardAiHints.isRemovedFromAiDecks(c.getRules()))
                .map(PaperCard::getName).distinct().toList();
        if (!aiBad.isEmpty()) {
            info.add(check("ai", cards(aiBad.size()) + " Forge marks as ones its AI can't play well (AI:RemoveDeck). "
                    + "This only matters when an AI plays the deck.", aiBad));
        }
        if (side != null && !side.isEmpty()) {
            List<String> companions = new ArrayList<>();
            side.forEach(e -> companions.add(e.getKey().getName()));
            info.add(check("companion", "Companion, outside the deck.", companions));
        }
        if (p != null) {
            List<String> leftOut = p.entries.stream().filter(e -> (e.sec == Sec.SIDE || e.sec == Sec.SKIP) && e.card != null)
                    .map(e -> counted(e.name, e.count)).toList();
            if (!leftOut.isEmpty()) {
                info.add(check("leftOut", "Left out: sideboard and maybeboard cards.", leftOut));
            }
            List<String> sets = p.entries.stream().filter(e -> e.unknownSet != null).map(e -> e.name + " (" + e.unknownSet + ")").toList();
            if (!sets.isEmpty()) {
                info.add(check("printing", "Forge doesn't have these printings; another printing of the same card is used.", sets));
            }
            if (!p.ignored.isEmpty()) {
                info.add(check("ignored", "Lines that aren't cards, skipped.", p.ignored));
            }
        }

        o.add("errors", errors);
        o.add("warnings", warnings);
        o.add("info", info);
        o.addProperty("cards", count);

        // the list itself, by section
        JsonObject list = new JsonObject();
        list.add("commanders", names(deck.get(DeckSection.Commander)));
        list.add("main", names(main));
        list.add("companion", names(side));
        o.add("list", list);
        JsonArray cmd = new JsonArray();
        commanders.forEach(c -> cmd.add(c.getName()));
        o.add("commanders", cmd);

        // the tags the lobby shows (Classifier)
        JsonObject tags = Classifier.deck(deck);
        o.add("tags", tags.get("tags"));
        o.add("combos", tags.get("combos"));

        if (p != null) {
            o.addProperty("commanderFromList", p.commanderFromList);
            // the cards that could lead the deck, and who each can pair with
            JsonObject candidates = new JsonObject();
            if (!p.commanderFromList) {
                List<PaperCard> can = new ArrayList<>();
                for (Entry e : p.entries) {
                    if (e.card != null && e.sec == Sec.MAIN && e.card.getRules().canBeCommander() && !can.contains(e.card)) {
                        can.add(e.card);
                    }
                }
                commanders.forEach(c -> { if (!can.contains(c)) can.add(c); });
                can.sort(Comparator.comparing(PaperCard::getName));
                for (PaperCard a : can) {
                    JsonArray partners = new JsonArray();
                    for (PaperCard b : can) {
                        if (a != b && a.getRules().canBePartnerCommanders(b.getRules())) {
                            partners.add(b.getName());
                        }
                    }
                    candidates.add(a.getName(), partners);
                }
            }
            o.add("candidates", candidates);
        }
        return o;
    }

    private static JsonArray names(CardPool pool) {
        JsonArray a = new JsonArray();
        if (pool == null) {
            return a;
        }
        List<Map.Entry<PaperCard, Integer>> es = new ArrayList<>();
        pool.forEach(es::add);
        es.sort(Comparator.comparing(e -> e.getKey().getName()));
        for (Map.Entry<PaperCard, Integer> e : es) {
            a.add(counted(e.getKey().getName(), e.getValue()));
        }
        return a;
    }

    // ---------------------------------------------------------------------------------------------- files

    /** A deck's name as it can stand in a file name: the name the deck is saved and listed under. */
    static String cleanName(String name) {
        String safe = name.replaceAll("[/\\\\:*?\"<>|\\x00-\\x1f]", "-").replaceAll("\\s+", " ").replaceAll("^[.\\s]+", "").trim();
        if (safe.length() > 120) {
            safe = safe.substring(0, 120).trim();
        }
        return safe.isEmpty() ? "Imported deck" : safe;
    }

    static File fileFor(String name) {
        return new File(dir(), cleanName(name) + ".dck");
    }

    /**
     * Writes the deck the way the test decks in decks/ are written: "1 Card Name" per line, no set codes, which
     * nothing here uses (the app finds pictures by name) and which Forge would otherwise fill in with whatever
     * printing it likes best.
     */
    static void write(Deck deck, File f) throws IOException {
        StringBuilder sb = new StringBuilder("[metadata]\nName=").append(deck.getName()).append('\n');
        for (DeckSection s : List.of(DeckSection.Commander, DeckSection.Main, DeckSection.Sideboard)) {
            CardPool pool = deck.get(s);
            if (pool == null || pool.isEmpty()) {
                continue;
            }
            sb.append('[').append(s.name()).append("]\n");
            Map<String, Integer> byName = new java.util.LinkedHashMap<>();
            pool.forEach(e -> byName.merge(e.getKey().getName(), e.getValue(), Integer::sum));
            byName.forEach((n, c) -> sb.append(c).append(' ').append(n).append('\n'));
        }
        dir().mkdirs();
        Files.writeString(f.toPath(), sb.toString(), StandardCharsets.UTF_8);
    }

    static boolean isMine(File f) {
        try {
            return f.getCanonicalFile().getParentFile().equals(dir().getCanonicalFile()) && f.getName().endsWith(".dck");
        } catch (IOException ex) {
            return false;
        }
    }

    /** Every card by name over the deck's commanders, main deck and companion. */
    private static Map<String, Integer> counts(Deck d) {
        Map<String, Integer> m = new TreeMap<>();
        for (DeckSection s : List.of(DeckSection.Commander, DeckSection.Main, DeckSection.Sideboard)) {
            CardPool pool = d.get(s);
            if (pool != null) {
                pool.forEach(e -> m.merge(e.getKey().getName(), e.getValue(), Integer::sum));
            }
        }
        return m;
    }

    /** What replacing old with new changes: {"added":[...],"removed":[...]} with counts. */
    static JsonObject changes(Deck old, Deck now) {
        Map<String, Integer> a = counts(old);
        Map<String, Integer> b = counts(now);
        JsonArray added = new JsonArray();
        JsonArray removed = new JsonArray();
        Set<String> all = new java.util.TreeSet<>(a.keySet());
        all.addAll(b.keySet());
        for (String n : all) {
            int d = b.getOrDefault(n, 0) - a.getOrDefault(n, 0);
            if (d > 0) {
                added.add(counted(n, d));
            } else if (d < 0) {
                removed.add(counted(n, -d));
            }
        }
        JsonObject o = new JsonObject();
        o.add("added", added);
        o.add("removed", removed);
        List<String> oc = old.getCommanders().stream().map(PaperCard::getName).toList();
        List<String> nc = now.getCommanders().stream().map(PaperCard::getName).toList();
        if (!oc.equals(nc)) {
            o.addProperty("commander", String.join(" & ", oc) + " → " + String.join(" & ", nc));
        }
        return o;
    }

    /** The saved decks, each with its tags, as the lobby lists them. */
    static JsonArray myDecks() {
        JsonArray list = new JsonArray();
        File[] files = dir().listFiles((d, n) -> n.endsWith(".dck"));
        if (files == null) {
            return list;
        }
        Arrays.sort(files, Comparator.comparing(f -> f.getName().toLowerCase(Locale.ROOT)));
        for (File f : files) {
            try {
                Deck d = DeckSerializer.fromFile(f);
                if (d == null) {
                    continue;
                }
                JsonObject o = Classifier.deck(d);
                o.addProperty("path", f.getAbsolutePath());
                list.add(o);
            } catch (RuntimeException ex) {
                System.err.println("[bridge] could not read " + f + ": " + ex);
            }
        }
        return list;
    }

    private static List<String> strings(JsonObject cmd, String key) {
        List<String> out = new ArrayList<>();
        if (cmd.has(key) && cmd.get(key).isJsonArray()) {
            cmd.getAsJsonArray(key).forEach(e -> out.add(e.getAsString()));
        }
        return out;
    }

    private static String str(JsonObject cmd, String key) {
        return cmd.has(key) && !cmd.get(key).isJsonNull() ? cmd.get(key).getAsString().trim() : "";
    }

    // ---------------------------------------------------------------------------------------------- commands

    static JsonObject importCheck(JsonObject cmd) {
        Parsed p = parse(str(cmd, "text"));
        Deck deck = build(p, "", strings(cmd, "commanders"));
        String suggested = suggestedName(p, deck);
        String name = cleanName(str(cmd, "name").isEmpty() ? suggested : str(cmd, "name"));
        deck.setName(name);
        JsonObject o = report(deck, p);
        o.addProperty("name", name);
        o.addProperty("suggestedName", suggested);
        File f = fileFor(name);
        if (f.isFile()) {
            o.addProperty("exists", f.getAbsolutePath());
            Deck old = DeckSerializer.fromFile(f);
            if (old != null) {
                o.add("changes", changes(old, deck));
            }
        }
        if (cmd.has("id")) {
            o.add("id", cmd.get("id"));
        }
        return o;
    }

    private static JsonObject saved(boolean ok, String message) {
        JsonObject o = new JsonObject();
        o.addProperty("t", "deckSaved");
        o.addProperty("ok", ok);
        if (message != null) {
            o.addProperty("message", message);
        }
        return o;
    }

    static JsonObject importSave(JsonObject cmd) {
        Parsed p = parse(str(cmd, "text"));
        Deck deck = build(p, "", strings(cmd, "commanders"));
        String name = cleanName(str(cmd, "name").isEmpty() ? suggestedName(p, deck) : str(cmd, "name"));
        deck.setName(name);
        JsonObject report = report(deck, p);
        if (report.getAsJsonArray("errors").size() > 0) {
            return saved(false, "The deck has errors: " + report.getAsJsonArray("errors").get(0).getAsJsonObject().get("text").getAsString());
        }
        File f = fileFor(name);
        boolean replace = cmd.has("replace") && cmd.get("replace").getAsBoolean();
        JsonObject o = saved(true, null);
        if (f.isFile()) {
            if (!replace) {
                return saved(false, "A deck called \"" + name + "\" is already saved.");
            }
            Deck old = DeckSerializer.fromFile(f);
            if (old != null) {
                o.add("changes", changes(old, deck));
            }
        }
        try {
            write(deck, f);
        } catch (IOException ex) {
            return saved(false, "Could not save " + f + ": " + ex.getMessage());
        }
        o.addProperty("path", f.getAbsolutePath());
        o.addProperty("name", name);
        o.addProperty("replaced", replace && o.has("changes"));
        return o;
    }

    static JsonObject view(JsonObject cmd) {
        File f = new File(str(cmd, "path"));
        Deck deck = f.isFile() ? DeckSerializer.fromFile(f) : null;
        JsonObject o;
        if (deck == null) {
            o = new JsonObject();
            o.addProperty("t", "deckCheck");
            o.addProperty("message", "Could not read " + f.getName());
        } else {
            o = report(deck, null);
            o.addProperty("name", deck.getName());
        }
        o.addProperty("path", f.getAbsolutePath());
        if (cmd.has("id")) {
            o.add("id", cmd.get("id"));
        }
        return o;
    }

    static JsonObject rename(JsonObject cmd) {
        File from = new File(str(cmd, "path"));
        String name = str(cmd, "name").isEmpty() ? "" : cleanName(str(cmd, "name"));
        if (!isMine(from) || !from.isFile()) {
            return saved(false, "Only decks in the My decks folder can be renamed.");
        }
        if (name.isEmpty()) {
            return saved(false, "The name is empty.");
        }
        File to = fileFor(name);
        boolean sameFile = to.getAbsolutePath().equalsIgnoreCase(from.getAbsolutePath());
        if (to.exists() && !sameFile) {
            return saved(false, "A deck called \"" + name + "\" is already saved.");
        }
        Deck deck = DeckSerializer.fromFile(from);
        if (deck == null) {
            return saved(false, "Could not read " + from.getName());
        }
        deck.setName(name);
        try {
            write(deck, sameFile ? from : to);
        } catch (IOException ex) {
            return saved(false, "Could not save " + to + ": " + ex.getMessage());
        }
        if (!sameFile && !from.delete()) {
            System.err.println("[bridge] rename: could not remove " + from);
        }
        JsonObject o = saved(true, null);
        o.addProperty("path", to.getAbsolutePath());
        o.addProperty("name", name);
        return o;
    }

    static JsonObject myDecksMessage() {
        JsonObject o = new JsonObject();
        o.addProperty("t", "myDecks");
        o.add("decks", myDecks());
        o.addProperty("dir", dir().getAbsolutePath());
        return o;
    }
}
