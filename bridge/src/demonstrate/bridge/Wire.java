package demonstrate.bridge;

import java.io.PrintStream;
import java.util.Map;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonElement;
import com.google.gson.JsonNull;
import com.google.gson.JsonObject;

/**
 * The protocol channel: one JSON object per line. Engine -> app on the real stdout,
 * app -> engine on stdin. Also owns the table of blocking questions ("asks") the
 * engine is waiting on.
 */
final class Wire {
    private final PrintStream out;
    private final Gson gson = new GsonBuilder().disableHtmlEscaping().serializeNulls().create();
    private final AtomicInteger nextAskId = new AtomicInteger(1);
    private final Map<Integer, CompletableFuture<JsonElement>> pending = new ConcurrentHashMap<>();

    Wire(PrintStream out) {
        this.out = out;
    }

    synchronized void send(JsonObject message) {
        out.println(gson.toJson(message));
        out.flush();
    }

    void send(String type) {
        JsonObject o = new JsonObject();
        o.addProperty("t", type);
        send(o);
    }

    /** Sends a question and blocks the calling thread until the app answers it. Returns JsonNull if cancelled. */
    JsonElement ask(JsonObject request) {
        int id = nextAskId.getAndIncrement();
        CompletableFuture<JsonElement> future = new CompletableFuture<>();
        pending.put(id, future);
        request.addProperty("t", "ask");
        request.addProperty("id", id);
        send(request);
        try {
            JsonElement answer = future.get();
            return answer == null ? JsonNull.INSTANCE : answer;
        } catch (Exception e) {
            return JsonNull.INSTANCE;
        } finally {
            pending.remove(id);
        }
    }

    void answer(int id, JsonElement value) {
        CompletableFuture<JsonElement> future = pending.get(id);
        if (future != null) {
            future.complete(value);
        }
    }

    /** Releases every thread blocked in ask(), e.g. when the game is torn down. */
    void cancelAll() {
        for (CompletableFuture<JsonElement> f : pending.values()) {
            f.complete(JsonNull.INSTANCE);
        }
    }
}
