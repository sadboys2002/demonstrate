package demonstrate.bridge;

import java.io.File;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.Date;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;

import forge.card.CardEdition;
import forge.card.CardRules;
import forge.card.ColorSet;
import forge.deck.Deck;
import forge.deck.DeckGroup;
import forge.deck.DeckSection;
import forge.gamemodes.limited.BoosterDraft;
import forge.gamemodes.limited.CustomLimited;
import forge.gamemodes.limited.IBoosterDraft;
import forge.gamemodes.limited.LimitedDeckEvaluator;
import forge.gamemodes.limited.LimitedPlayer;
import forge.gamemodes.limited.LimitedPoolType;
import forge.item.PaperCard;
import forge.item.generation.UnOpenedProduct;
import forge.localinstance.properties.ForgeConstants;
import forge.model.CardBlock;
import forge.model.FModel;
import forge.util.FileUtil;
import forge.util.NameGenerator;

/**
 * Booster draft (docs/draft-mode-plan.md, phase 1): you and seven AI drafters open packs of a set or a cube, pick a
 * card each and pass the rest, three packs in all. Forge does the drafting, the AI's picks (its pick rankings, then
 * its colors) and the AI's 40-card decks; this class runs it without Forge's dialogs and talks to the app:
 *
 *   app -> engine: {"t":"draftSets"}                         answered by {"t":"draftSets","sets":[...],"cubes":[...]}
 *                  {"t":"draftStart","id":"set:DOM"|"cube:<file>"[,"seed":N]}   answered by the first draftPack
 *                  {"t":"draftPick","card":i}   i: the card's place in the pack as sent; answered by the next
 *                                              draftPack, or draftDone after the last pick
 *                  {"t":"draftSuggest","name":"<draft>"[,"landSet":"DOM"]}   Forge's deck from my pool, answered by
 *                                              draftSuggested {"name","main":[card...],"basics":{"Plains":n...},"colors"}
 *                  {"t":"draftSave","name":"<draft>","main":[{"name","set","number"}...],"basics":{...}[,"landSet"]}
 *                                              my deck: those pool cards and basic lands, the rest of the pool its
 *                                              sideboard; answered by draftSaved {"ok","name","cards","message"}
 *   engine -> app: {"t":"draftPack","name","pack","packs","pick","cards":[card...],"picks":[card...]}
 *                  {"t":"draftDone","name","file","landSet","pool":[card...],"drafters":[{"seat","name","colors","value","deck":[card...]}]}
 *                  {"t":"draftError","message"}
 *
 * A card is {"name","set","number","rarity","type","cost","cmc","colors","text","power","toughness"}. A seed draws
 * the same packs and the same AI picks every time (Main's dice). The finished draft is saved as Forge saves one, a
 * deck group in Forge's draft folder: your picks as the sideboard of your deck, and the AI decks.
 *
 * Left out for now: Conspiracy (its draft-matters cards ask questions in Forge's own dialogs), Commander Legends-style
 * sets (a Commander draft, a later feature), and block drafts that mix sets; each set is drafted on its own.
 */
final class Draft {
    private Draft() {}

    /** Drafting runs on its own thread: the AI's picks take a moment, and the command reader must not wait. */
    private static final ExecutorService WORKER = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "demonstrate-draft");
        t.setDaemon(true);
        return t;
    });

    private static Session current;

    /** A draft in progress. */
    private static final class Session {
        final BoosterDraft draft;
        final String name;
        final List<PaperCard> picks = new ArrayList<>();
        List<PaperCard> shown = List.of();
        int round = 0;
        int pickInPack = 0;

        Session(BoosterDraft draft, String name) {
            this.draft = draft;
            this.name = name;
        }
    }

    /** A cube: Forge's draft for a .draft file in res/draft, set up as Forge does it but without asking. */
    private static final class CubeDraft extends BoosterDraft {
        CubeDraft(CustomLimited cube) {
            super(LimitedPoolType.Custom);
            int players = cube.getNumPlayers() == 0 ? N_PLAYERS : Math.max(2, Math.min(N_PLAYERS, cube.getNumPlayers()));
            setPodSize(players);
            UnOpenedProduct packs = new UnOpenedProduct(cube.getSealedProductTemplate(), cube.getCardPool());
            packs.setLimitedPool(cube.isSingleton());
            for (int i = 0; i < cube.getNumPacks(); i++) {
                product.add(packs);
            }
            IBoosterDraft.LAND_SET_CODE[0] = FModel.getMagicDb().getEditions().get(cube.getLandSetCode());
            IBoosterDraft.CUSTOM_RANKINGS_FILE[0] = cube.getCustomRankingsFileName();
            initializeBoosters();
        }
    }

    static void command(String type, JsonObject cmd, Wire wire) {
        WORKER.execute(() -> {
            try {
                switch (type) {
                    case "draftSets" -> wire.send(sets());
                    case "draftStart" -> wire.send(start(cmd));
                    case "draftPick" -> wire.send(pick(cmd));
                    case "draftSuggest" -> wire.send(suggest(cmd));
                    case "draftSave" -> wire.send(save(cmd));
                    default -> throw new IllegalArgumentException(type);
                }
            } catch (RuntimeException ex) {
                ex.printStackTrace();
                wire.send(error("The draft stopped: " + ex));
            }
        });
    }

    // ------------------------------------------------------------------ what can be drafted

    /** A set Forge has boosters for, by its block: the block says how many packs and which basic lands. */
    private record Drafted(CardBlock block, CardEdition edition) {}

    private static Map<String, Drafted> draftableSets() {
        Map<String, Drafted> out = new LinkedHashMap<>();
        for (CardBlock b : FModel.getBlocks()) {
            if (b.getCntBoostersDraft() <= 0 || b.getName().contains("Conspiracy")) {
                continue;
            }
            for (CardEdition e : b.getSets()) {
                if (e == null || out.containsKey(e.getCode()) || e.getDraftType() == CardEdition.DraftType.Commander
                        || !FModel.getMagicDb().getBoosters().contains(e.getCode())) {
                    continue;
                }
                out.put(e.getCode(), new Drafted(b, e));
            }
        }
        return out;
    }

    private static Map<String, CustomLimited> cubes() {
        Map<String, CustomLimited> out = new LinkedHashMap<>();
        File[] files = new File(ForgeConstants.DRAFT_DIR).listFiles((d, n) -> n.endsWith(".draft"));
        if (files == null) {
            return out;
        }
        java.util.Arrays.sort(files, Comparator.comparing(f -> f.getName().toLowerCase()));
        for (File f : files) {
            try {
                CustomLimited c = CustomLimited.parse(FileUtil.readFile(f), FModel.getDecks().getCubes());
                if (c != null && c.getCardPool() != null && !c.getCardPool().isEmpty()) {
                    out.put(f.getName(), c);
                }
            } catch (RuntimeException ex) {
                System.err.println("[bridge] draft: could not read " + f.getName() + ": " + ex);
            }
        }
        return out;
    }

    static JsonObject sets() {
        JsonObject o = new JsonObject();
        o.addProperty("t", "draftSets");
        SimpleDateFormat day = new SimpleDateFormat("yyyy-MM-dd");
        List<Drafted> sets = new ArrayList<>(draftableSets().values());
        sets.sort(Comparator.comparing((Drafted d) -> d.edition().getDate()).reversed());
        JsonArray a = new JsonArray();
        for (Drafted d : sets) {
            CardEdition e = d.edition();
            JsonObject s = new JsonObject();
            s.addProperty("id", "set:" + e.getCode());
            s.addProperty("code", e.getCode());
            s.addProperty("name", e.getName());
            s.addProperty("block", d.block().getName());
            s.addProperty("date", e.getDate() == null ? "" : day.format(e.getDate()));
            s.addProperty("type", String.valueOf(e.getType()));
            s.addProperty("packs", d.block().getCntBoostersDraft());
            // the AI drafts by Forge's pick rankings where it has them, by its card ratings elsewhere
            s.addProperty("ranked", new File(ForgeConstants.DRAFT_RANKINGS_FOLDER, e.getCode().toLowerCase() + ".rnk").isFile());
            a.add(s);
        }
        o.add("sets", a);
        JsonArray c = new JsonArray();
        for (Map.Entry<String, CustomLimited> en : cubes().entrySet()) {
            CustomLimited cube = en.getValue();
            JsonObject s = new JsonObject();
            s.addProperty("id", "cube:" + en.getKey());
            s.addProperty("name", cube.getName());
            s.addProperty("packs", cube.getNumPacks());
            s.addProperty("packSize", cube.getSealedProductTemplate().getNumberOfCardsExpected());
            s.addProperty("cards", cube.getCardPool().countAll());
            s.addProperty("players", cube.getNumPlayers() == 0 ? BoosterDraft.N_PLAYERS : cube.getNumPlayers());
            c.add(s);
        }
        o.add("cubes", c);
        return o;
    }

    // ------------------------------------------------------------------ drafting

    static JsonObject start(JsonObject cmd) {
        String id = cmd.get("id").getAsString();
        Main.seedDice(cmd.has("seed") ? cmd.get("seed").getAsLong() : null);
        BoosterDraft draft;
        String name;
        if (id.startsWith("set:")) {
            Drafted d = draftableSets().get(id.substring(4));
            if (d == null) {
                return error("Forge has no draft boosters for " + id.substring(4) + ".");
            }
            String code = d.edition().getCode();
            String[] boosters = new String[d.block().getCntBoostersDraft()];
            java.util.Arrays.fill(boosters, code);
            draft = BoosterDraft.createDraft(LimitedPoolType.Block, d.block(), boosters);
            name = d.edition().getName();
        } else if (id.startsWith("cube:")) {
            CustomLimited cube = cubes().get(id.substring(5));
            if (cube == null) {
                return error("There is no cube " + id.substring(5) + ".");
            }
            draft = new CubeDraft(cube);
            name = cube.getName();
        } else {
            return error("Unknown draft " + id + ".");
        }
        if (draft == null) {
            return error("Forge could not open the packs of " + id + ".");
        }
        // the AI drafters get names, as the opponents of a game do
        List<String> taken = new ArrayList<>();
        for (LimitedPlayer p : draft.getOpposingPlayers()) {
            String n = NameGenerator.getRandomName("Any", "Generic", taken);
            taken.add(n);
            p.setName(n);
        }
        Session s = new Session(draft, name);
        current = s;
        System.err.println("[bridge] draft: " + name + ", " + draft.getPodSize() + " players, " + draft.getNumRounds() + " packs");
        return next(s);
    }

    static JsonObject pick(JsonObject cmd) {
        Session s = current;
        if (s == null) {
            return error("No draft is going on.");
        }
        int i = cmd.get("card").getAsInt();
        if (i < 0 || i >= s.shown.size()) {
            return error("There is no card " + i + " in this pack.");
        }
        PaperCard c = s.shown.get(i);
        s.draft.setChoice(c);
        s.picks.add(c);
        return next(s);
    }

    /** The next pack in front of me, or the end of the draft. As Forge's own draft screen goes on after a pick. */
    private static JsonObject next(Session s) {
        if (s.draft.hasNextChoice()) {
            forge.deck.CardPool pool = s.draft.nextChoice();
            if (pool != null && !pool.isEmpty()) {
                if (s.draft.getRound() != s.round) {
                    s.round = s.draft.getRound();
                    s.pickInPack = 0;
                }
                s.pickInPack++;
                List<PaperCard> cards = new ArrayList<>(pool.toFlatList());
                s.shown = cards;
                JsonObject o = new JsonObject();
                o.addProperty("t", "draftPack");
                o.addProperty("name", s.name);
                o.addProperty("pack", s.round);
                o.addProperty("packs", s.draft.getNumRounds());
                o.addProperty("pick", s.pickInPack);
                o.addProperty("players", s.draft.getPodSize());
                o.add("cards", cards(cards));
                o.add("picks", cards(s.picks));
                return o;
            }
        }
        return finish(s);
    }

    private static JsonObject finish(Session s) {
        s.draft.postDraftActions();
        current = null;
        s.shown = List.of();
        Deck[] ai = s.draft.getComputerDecks();
        LimitedPlayer[] drafters = s.draft.getOpposingPlayers();

        // saved as Forge's draft screen saves one, under a name not yet taken
        Set<String> names = new HashSet<>();
        for (DeckGroup g : FModel.getDecks().getDraft()) {
            names.add(g.getName());
        }
        String base = s.name + " draft " + new SimpleDateFormat("yyyy-MM-dd HH.mm").format(new Date());
        String name = base;
        for (int n = 2; names.contains(name); n++) {
            name = base + " (" + n + ")";
        }
        LimitedPlayer me = s.draft.getHumanPlayer();
        Deck mine = (Deck) me.getDeck().copyTo(name);
        mine.setDraftNotes(me.getSerializedDraftNotes());
        DeckGroup group = new DeckGroup(name);
        group.setHumanDeck(mine);
        for (int i = 0; i < ai.length; i++) {
            ai[i].setName(drafters[i].getName());
            ai[i].setDraftNotes(drafters[i].getSerializedDraftNotes());
        }
        group.addAiDecks(ai);
        FModel.getDecks().getDraft().add(group);

        JsonObject o = new JsonObject();
        o.addProperty("t", "draftDone");
        o.addProperty("name", name);
        o.addProperty("file", new File(ForgeConstants.DECK_DRAFT_DIR, group.getBestFileName()).getAbsolutePath());
        CardEdition lands = IBoosterDraft.LAND_SET_CODE[0];
        o.addProperty("landSet", lands != null ? lands.getCode() : "");
        o.add("pool", cards(s.picks));
        JsonArray a = new JsonArray();
        for (int i = 0; i < ai.length; i++) {
            JsonObject d = new JsonObject();
            d.addProperty("seat", i + 1);
            d.addProperty("name", drafters[i].getName());
            List<PaperCard> main = ai[i].getMain().toFlatList();
            d.addProperty("colors", colors(main));
            // Forge's draft value of the deck (the average pick ranking of its cards, lower is better)
            d.addProperty("value", LimitedDeckEvaluator.getDeckDraftValue(ai[i]));
            d.add("deck", cards(main));
            List<PaperCard> side = ai[i].has(DeckSection.Sideboard) ? ai[i].get(DeckSection.Sideboard).toFlatList() : List.of();
            d.add("sideboard", cards(side));
            a.add(d);
        }
        o.add("drafters", a);
        System.err.println("[bridge] draft done: " + name + ", " + s.picks.size() + " picks");
        return o;
    }

    // ------------------------------------------------------------------ my deck

    static final List<String> BASICS = List.of("Plains", "Island", "Swamp", "Mountain", "Forest");

    /** Every card I drafted, as the saved draft holds them (deck and sideboard). */
    private static List<PaperCard> pool(DeckGroup g) {
        List<PaperCard> all = new ArrayList<>(g.getHumanDeck().getMain().toFlatList());
        if (g.getHumanDeck().has(DeckSection.Sideboard)) {
            all.addAll(g.getHumanDeck().get(DeckSection.Sideboard).toFlatList());
        }
        return all;
    }

    private static DeckGroup group(JsonObject cmd) {
        String name = cmd.get("name").getAsString();
        DeckGroup g = FModel.getDecks().getDraft().get(name);
        if (g == null || g.getHumanDeck() == null) {
            throw new IllegalArgumentException("There is no saved draft \"" + name + "\".");
        }
        return g;
    }

    /** A basic land from the draft's land set, else any printing Forge has. */
    private static PaperCard basic(String name, String landSet) {
        PaperCard c = landSet == null || landSet.isEmpty() ? null : FModel.getMagicDb().getCommonCards().getCard(name, landSet);
        return c != null ? c : FModel.getMagicDb().getCommonCards().getCard(name);
    }

    private static String landSet(JsonObject cmd) {
        return cmd.has("landSet") && !cmd.get("landSet").isJsonNull() ? cmd.get("landSet").getAsString() : null;
    }

    /** Forge's sealed deck builder on my pool: it picks the two best colors by its rankings and builds 40 cards. */
    static JsonObject suggest(JsonObject cmd) {
        DeckGroup g;
        try {
            g = group(cmd);
        } catch (IllegalArgumentException ex) {
            return error(ex.getMessage());
        }
        List<PaperCard> pool = pool(g);
        pool.removeIf(c -> c.getRules().getType().isBasicLand());
        Deck d = new forge.gamemodes.limited.SealedDeckBuilder(new ArrayList<>(pool)).buildDeck(landSet(cmd));
        JsonObject o = new JsonObject();
        o.addProperty("t", "draftSuggested");
        o.addProperty("name", g.getName());
        List<PaperCard> main = new ArrayList<>();
        Map<String, Integer> basics = new LinkedHashMap<>();
        for (PaperCard c : d.getMain().toFlatList()) {
            if (c.getRules().getType().isBasicLand()) {
                basics.merge(c.getName(), 1, Integer::sum);
            } else {
                main.add(c);
            }
        }
        o.add("main", cards(main));
        JsonObject b = new JsonObject();
        basics.forEach(b::addProperty);
        o.add("basics", b);
        o.addProperty("colors", colors(main));
        return o;
    }

    /** My deck from my pool: the cards named and the basic lands, checked by Forge's limited rules, then saved. */
    static JsonObject save(JsonObject cmd) {
        JsonObject o = new JsonObject();
        o.addProperty("t", "draftSaved");
        DeckGroup g;
        try {
            g = group(cmd);
        } catch (IllegalArgumentException ex) {
            o.addProperty("ok", false);
            o.addProperty("message", ex.getMessage());
            return o;
        }
        o.addProperty("name", g.getName());
        List<PaperCard> side = pool(g);
        List<PaperCard> main = new ArrayList<>();
        for (com.google.gson.JsonElement e : cmd.getAsJsonArray("main")) {
            JsonObject want = e.getAsJsonObject();
            String name = want.get("name").getAsString();
            String set = want.has("set") ? want.get("set").getAsString() : "";
            String number = want.has("number") ? want.get("number").getAsString() : "";
            PaperCard found = side.stream().filter(c -> c.getName().equals(name) && c.getEdition().equals(set)
                    && c.getCollectorNumber().equals(number)).findFirst()
                    .orElse(side.stream().filter(c -> c.getName().equals(name)).findFirst().orElse(null));
            if (found == null) {
                o.addProperty("ok", false);
                o.addProperty("message", name + " is not in your pool" + (main.stream().anyMatch(c -> c.getName().equals(name)) ? " that many times." : "."));
                return o;
            }
            side.remove(found);
            main.add(found);
        }
        if (cmd.has("basics")) {
            for (Map.Entry<String, com.google.gson.JsonElement> en : cmd.getAsJsonObject("basics").entrySet()) {
                if (!BASICS.contains(en.getKey())) {
                    continue;
                }
                PaperCard land = basic(en.getKey(), landSet(cmd));
                for (int i = 0; i < en.getValue().getAsInt(); i++) {
                    main.add(land);
                }
            }
        }
        Deck deck = new Deck(g.getName());
        deck.getMain().add(main);
        deck.getOrCreate(DeckSection.Sideboard).add(side);
        deck.setDraftNotes(g.getHumanDeck().getDraftNotes());
        String problem = forge.deck.DeckFormat.Limited.getDeckConformanceProblem(deck);
        o.addProperty("cards", main.size());
        if (problem != null) {
            o.addProperty("ok", false);
            o.addProperty("message", "The deck " + problem + ".");
            return o;
        }
        g.setHumanDeck(deck);
        FModel.getDecks().getDraft().add(g);
        o.addProperty("ok", true);
        long spare = side.stream().filter(c -> !c.getRules().getType().isBasicLand()).count();
        o.addProperty("message", "Saved: " + main.size() + " cards, " + spare + " more in the sideboard.");
        return o;
    }

    /**
     * The two decks of a draft game: mine as saved in the draft, and the AI drafter's in that seat (1 to 7). Refused
     * when mine breaks Forge's limited rules (fewer than 40 cards: a draft whose deck was never built).
     */
    static List<Deck> matchDecks(JsonObject draft) {
        DeckGroup g = group(draft);
        int seat = draft.has("opponent") ? draft.get("opponent").getAsInt() : 1;
        List<Deck> ai = g.getAiDecks();
        if (seat < 1 || seat > ai.size()) {
            throw new IllegalArgumentException("The draft has no AI drafter in seat " + seat + ".");
        }
        Deck mine = g.getHumanDeck();
        String problem = forge.deck.DeckFormat.Limited.getDeckConformanceProblem(mine);
        if (problem != null) {
            throw new IllegalArgumentException("Your deck " + problem + ". Build and save it first.");
        }
        return List.of(mine, ai.get(seat - 1));
    }

    // ------------------------------------------------------------------ cards

    static JsonArray cards(List<PaperCard> list) {
        JsonArray a = new JsonArray();
        for (PaperCard c : list) {
            a.add(card(c));
        }
        return a;
    }

    static JsonObject card(PaperCard c) {
        JsonObject o = new JsonObject();
        CardRules r = c.getRules();
        o.addProperty("name", c.getName());
        o.addProperty("set", c.getEdition());
        o.addProperty("number", c.getCollectorNumber());
        o.addProperty("rarity", String.valueOf(c.getRarity()));
        o.addProperty("type", r.getType().toString());
        o.addProperty("cost", r.getManaCost() == null ? "" : r.getManaCost().toString());
        o.addProperty("cmc", r.getManaCost() == null ? 0 : r.getManaCost().getCMC());
        o.addProperty("colors", colors(r.getColor()));
        o.addProperty("text", r.getOracleText() == null ? "" : r.getOracleText());
        if (r.getType().isCreature()) {
            o.addProperty("power", r.getPower());
            o.addProperty("toughness", r.getToughness());
        }
        o.addProperty("land", r.getType().isLand());
        return o;
    }

    static String colors(ColorSet c) {
        StringBuilder b = new StringBuilder();
        if (c.hasWhite()) b.append('W');
        if (c.hasBlue()) b.append('U');
        if (c.hasBlack()) b.append('B');
        if (c.hasRed()) b.append('R');
        if (c.hasGreen()) b.append('G');
        return b.toString();
    }

    /** The colors of a deck's spells (its lands left out), WUBRG order. */
    static String colors(List<PaperCard> cards) {
        byte all = 0;
        for (PaperCard c : cards) {
            if (!c.getRules().getType().isLand()) {
                all |= c.getRules().getColor().getColor();
            }
        }
        return colors(ColorSet.fromMask(all));
    }

    private static JsonObject error(String message) {
        JsonObject o = new JsonObject();
        o.addProperty("t", "draftError");
        o.addProperty("message", message);
        return o;
    }
}
