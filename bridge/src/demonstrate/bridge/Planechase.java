package demonstrate.bridge;

import java.util.ArrayList;
import java.util.List;

import forge.item.PaperCard;
import forge.model.FModel;
import forge.util.MyRandom;

/** Commander with Planechase (CR 901): the planar decks the players bring. */
final class Planechase {
    private Planechase() {}

    /** Cards in a planar deck: the least the rules allow (CR 901.3). */
    static final int SIZE = 10;
    /** At most this many phenomena in a deck (CR 901.3). */
    static final int PHENOMENA = 2;

    /**
     * Ten different planar cards, at most two of them phenomena, drawn with the game's dice (MyRandom: a seeded game
     * draws the same decks). Forge's own generator (DeckgenUtil.generatePlanarPool) makes decks of 10 to all of the
     * planes, where the rules' smallest deck keeps the planes changing.
     */
    static List<PaperCard> planarDeck() {
        List<PaperCard> all = new ArrayList<>(FModel.getPlanechaseCards().toFlatList());
        // one printing per card
        java.util.Map<String, PaperCard> byName = new java.util.TreeMap<>();
        for (PaperCard c : all) {
            byName.putIfAbsent(c.getName(), c);
        }
        List<PaperCard> pool = new ArrayList<>(byName.values());
        List<PaperCard> deck = new ArrayList<>();
        int phenomena = 0;
        while (deck.size() < SIZE && !pool.isEmpty()) {
            PaperCard c = pool.remove(MyRandom.getRandom().nextInt(pool.size()));
            boolean phenomenon = c.getRules().getType().isPhenomenon();
            if (phenomenon && phenomena >= PHENOMENA) {
                continue;
            }
            if (!phenomenon && !c.getRules().getType().isPlane()) {
                continue;
            }
            if (phenomenon) {
                phenomena++;
            }
            deck.add(c);
        }
        return deck;
    }
}
