/*
 * OpenLP - Open Source Lyrics Projection
 * Copyright (c) 2008 OpenLP Developers
 *
 * This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
 * License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later
 * version. It is distributed WITHOUT ANY WARRANTY. See <https://www.gnu.org/licenses/>.
 */
package org.openlp.presenter;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.LinkProperties;
import android.net.Network;
import android.net.RouteInfo;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.util.Log;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Looks for every OpenLP which is open in the local network. It asks the ports of openlp/core/api/discovery.py, and who
 * is there answers. Nothing leaves the local network.
 */
final class Discovery {
    interface Listener {
        /** @param found Who has answered in the last seconds. It is called in the main thread. */
        void onFound(List<Computer> found);
    }

    /** An OpenLP which is open */
    static final class Computer {
        final String id;
        final String name;
        final String program;
        /** "host:port" */
        final String address;
        private long seen;

        Computer(String id, String name, String program, String address) {
            this.id = id;
            this.name = name;
            this.program = program;
            this.address = address;
        }
    }

    private static final int[] PORTS = {4320, 4321, 4322};
    private static final byte[] QUESTION = "OPENLP-WHO-IS-THERE 1".getBytes(StandardCharsets.US_ASCII);
    private static final int FIRST_TIME = 700;
    private static final int ROUND_TIME = 2500;
    /** Who has been closed goes out of the list after some rounds without an answer */
    private static final int KEEP_TIME = 9000;
    private static final int MAX_NAME = 60;
    /** Some routers do not pass on what is sent to everybody, so every few rounds each address is asked too */
    private static final int ROUNDS_FOR_EACH = 6;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Context context;
    private final Listener listener;
    private volatile Thread thread;

    Discovery(Context context, Listener listener) {
        this.context = context;
        this.listener = listener;
    }

    void start() {
        if (thread != null) {
            return;
        }
        thread = new Thread(this::run, "discovery");
        thread.start();
    }

    /** The thread ends after its round */
    void stop() {
        thread = null;
    }

    private boolean isWanted() {
        return Thread.currentThread() == thread;
    }

    private void run() {
        Map<String, Computer> computers = new LinkedHashMap<>();
        while (isWanted()) {
            try (DatagramSocket socket = new DatagramSocket()) {
                socket.setBroadcast(true);
                for (int round = 0; isWanted(); round++) {
                    // First the quick way, which is enough in most networks. The others are only asked while it finds
                    // nobody, and now and then afterwards.
                    boolean isEach = round > 0 && (computers.isEmpty() ? round % 2 == 1 : round % ROUNDS_FOR_EACH == 0);
                    ask(socket, isEach, computers);
                    listen(socket, computers, round == 0 ? FIRST_TIME : ROUND_TIME);
                    long now = SystemClock.elapsedRealtime();
                    computers.values().removeIf(computer -> now - computer.seen > KEEP_TIME);
                    publish(computers);
                }
            } catch (IOException error) {
                // The device can have changed its network: it begins again with the new one
                Log.w("OpenLP", "Unable to look for the computers", error);
                SystemClock.sleep(1000);
            }
        }
    }

    private void publish(Map<String, Computer> computers) {
        Thread sender = Thread.currentThread();
        List<Computer> found = new ArrayList<>(computers.values());
        Collections.sort(found, (one, other) -> (one.name + one.address).compareToIgnoreCase(other.name + other.address));
        handler.post(() -> {
            if (sender == thread) {
                listener.onFound(found);
            }
        });
    }

    private void ask(DatagramSocket socket, boolean isEach, Map<String, Computer> computers) throws IOException {
        List<InetAddress> targets = new ArrayList<>();
        try {
            for (Computer computer : computers.values()) {
                // It is an address and not a name. Another OpenLP can be open there too.
                targets.add(InetAddress.getByName(Address.getHost(computer.address)));
            }
            addGateways(targets);
            for (NetworkInterface network : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!network.isUp() || network.isLoopback()) {
                    continue;
                }
                for (InterfaceAddress own : network.getInterfaceAddresses()) {
                    if (!(own.getAddress() instanceof Inet4Address) || !Address.isLocal(own.getAddress().getHostAddress())) {
                        continue;
                    }
                    if (own.getBroadcast() != null) {
                        targets.add(own.getBroadcast());
                    }
                    // A larger network is not asked address by address, only the part around this device
                    if (isEach) {
                        byte[] address = own.getAddress().getAddress();
                        byte last = address[3];
                        for (int host = 1; host < 255; host++) {
                            if ((byte) host != last) {
                                address[3] = (byte) host;
                                targets.add(InetAddress.getByAddress(address));
                            }
                        }
                    }
                }
            }
        } catch (IOException error) {
            Log.w("OpenLP", "Unable to read the networks", error);
        }
        int count = 0;
        for (InetAddress target : targets) {
            if (++count % 8 == 0) {
                // The Wi-Fi loses what comes all at once. Who has already answered is shown in the meantime.
                listen(socket, computers, 5);
            }
            if (!isWanted()) {
                return;
            }
            for (int port : PORTS) {
                try {
                    socket.send(new DatagramPacket(QUESTION, QUESTION.length, target, port));
                } catch (IOException ignored) {
                    // Nobody is at this address
                }
            }
        }
    }

    /** A computer which gives its connection to the others, for example with the hotspot of Windows, is their router */
    private void addGateways(List<InetAddress> targets) {
        ConnectivityManager manager = context.getSystemService(ConnectivityManager.class);
        for (Network network : manager.getAllNetworks()) {
            LinkProperties properties = manager.getLinkProperties(network);
            if (properties == null) {
                continue;
            }
            for (RouteInfo route : properties.getRoutes()) {
                InetAddress gateway = route.getGateway();
                if (gateway instanceof Inet4Address && Address.isLocal(gateway.getHostAddress())
                        && !targets.contains(gateway)) {
                    targets.add(gateway);
                }
            }
        }
    }

    private void listen(DatagramSocket socket, Map<String, Computer> computers, int time) throws IOException {
        long end = SystemClock.elapsedRealtime() + time;
        byte[] buffer = new byte[1024];
        long left;
        while (isWanted() && (left = end - SystemClock.elapsedRealtime()) > 0) {
            DatagramPacket packet = new DatagramPacket(buffer, buffer.length);
            socket.setSoTimeout((int) Math.min(left, 500));
            try {
                socket.receive(packet);
            } catch (SocketTimeoutException ignored) {
                continue;
            }
            Computer computer = read(new String(packet.getData(), 0, packet.getLength(), StandardCharsets.UTF_8),
                    packet.getAddress().getHostAddress());
            if (computer == null) {
                continue;
            }
            Computer known = computers.get(computer.id);
            if (known == null || !known.address.equals(computer.address)
                    && SystemClock.elapsedRealtime() - known.seen > KEEP_TIME / 2) {
                computers.put(computer.id, computer);
                known = computer;
                known.seen = SystemClock.elapsedRealtime();
                // It is shown at once, without waiting for the others
                publish(computers);
            } else if (known.address.equals(computer.address)) {
                known.seen = SystemClock.elapsedRealtime();
            }
        }
    }

    /** Anybody in the network can answer, so only what can be an OpenLP is taken */
    static Computer read(String answer, String host) {
        try {
            JSONObject values = new JSONObject(answer);
            int port = values.getInt("port");
            String id = values.getString("id");
            if (port < 1 || port > 65535 || id.isEmpty() || !Address.isLocal(host)) {
                return null;
            }
            return new Computer(id, clean(values.getString("computer")), clean(values.getString("openlp")),
                    host + ":" + port);
        } catch (JSONException error) {
            return null;
        }
    }

    private static String clean(String text) {
        String value = text.replaceAll("\\p{C}", " ").trim();
        return value.length() > MAX_NAME ? value.substring(0, MAX_NAME) : value;
    }
}
