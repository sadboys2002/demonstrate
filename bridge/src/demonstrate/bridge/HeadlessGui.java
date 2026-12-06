package demonstrate.bridge;

import java.lang.reflect.InvocationHandler;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.function.Supplier;

import forge.gamemodes.match.HostedMatch;
import forge.gui.interfaces.IGuiBase;
import forge.gui.interfaces.IGuiGame;

/**
 * Forge's platform layer (IGuiBase) with no platform behind it. Only the handful of
 * methods the engine needs to run a match do anything; the rest (audio, skins, file
 * dialogs, downloads...) return an empty default through a dynamic proxy.
 */
final class HeadlessGui {
    private static volatile Thread edtThread;
    private static final ExecutorService EDT = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "demonstrate-edt");
        t.setDaemon(true);
        edtThread = t;
        return t;
    });

    private HeadlessGui() {
    }

    static boolean onEdt() {
        return Thread.currentThread() == edtThread;
    }

    static Future<?> later(Runnable r) {
        return EDT.submit(() -> {
            try {
                r.run();
            } catch (Throwable ex) {
                ex.printStackTrace();
            }
        });
    }

    static void andWait(Runnable r) {
        if (onEdt()) {
            r.run();
            return;
        }
        try {
            later(r).get();
        } catch (Exception e) {
            e.printStackTrace();
        }
    }

    /** Told about uncaught engine exceptions, which otherwise leave the game silently stuck. */
    static volatile java.util.function.Consumer<String> onCrash;

    static IGuiBase create(String assetsDir, Supplier<IGuiGame> guiFactory) {
        final String assets = assetsDir.endsWith("/") ? assetsDir : assetsDir + "/";
        InvocationHandler handler = (Object proxy, Method method, Object[] args) -> {
            switch (method.getName()) {
                case "getAssetsDir":
                    return assets;
                case "isRunningOnDesktop":
                    return true;
                case "isLibgdxPort":
                    return false;
                case "getCurrentVersion":
                    return "demonstrate-bridge";
                case "getUserAgent":
                    return "demonstrate";
                case "isGuiThread":
                    return onEdt();
                case "invokeInEdtNow":
                case "invokeInEdtAndWait":
                    andWait((Runnable) args[0]);
                    return null;
                case "invokeInEdtLater":
                    later((Runnable) args[0]);
                    return null;
                case "runBackgroundTask":
                    Thread t = new Thread((Runnable) args[1], "demonstrate-background");
                    t.setDaemon(true);
                    t.start();
                    return null;
                case "getNewGuiGame":
                    return guiFactory.get();
                case "hostMatch":
                    return new HostedMatch();
                case "encodeSymbols":
                    return args[0];
                case "getScreenScale":
                    return 1f;
                case "showBugReportDialog":
                    System.err.println("[forge bug report] " + args[0] + "\n" + args[1]);
                    // third argument: Forge considers this fatal (an uncaught exception, usually on the game thread)
                    if (Boolean.TRUE.equals(args[2]) && onCrash != null) {
                        onCrash.accept(String.valueOf(args[1]));
                    }
                    return null;
                case "hashCode":
                    return System.identityHashCode(proxy);
                case "equals":
                    return proxy == args[0];
                case "toString":
                    return "HeadlessGui";
                default:
                    break;
            }
            if (method.isDefault()) {
                return InvocationHandler.invokeDefault(proxy, method, args);
            }
            Class<?> rt = method.getReturnType();
            if (rt == boolean.class) return false;
            if (rt == int.class) return 0;
            if (rt == float.class) return 0f;
            if (rt == long.class) return 0L;
            if (rt == double.class) return 0d;
            return null;
        };
        return (IGuiBase) Proxy.newProxyInstance(IGuiBase.class.getClassLoader(), new Class<?>[] { IGuiBase.class }, handler);
    }
}
