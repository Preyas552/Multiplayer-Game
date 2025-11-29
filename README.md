# Multiplayer Game Simulation with Clock Synchronization

## Overview
This project simulates a real-time multiplayer game where two players can move and shoot. The key feature is the implementation of **Cristian's Algorithm** to synchronize player clocks and ensure fair action ordering despite simulated clock drift and network latency.

## Files
- `server.py`: The central game server. Handles connections, synchronizes time, and orders actions.
- `client.py`: The game client. Connects to the server, simulates clock drift, and displays the game state.
- `common.py`: Shared classes and configuration (Clock, Action, GameConfig).

## How to Run
1. **Start the Server**:
   ```bash
   python server.py
   ```
   The server will wait for 2 players to connect.

2. **Start Player 1**:
   Open a new terminal and run:
   ```bash
   python client.py
   ```

3. **Start Player 2**:
   Open another terminal and run:
   ```bash
   python client.py
   ```

4. **Controls**:
   - `W`, `A`, `S`, `D`: Move
   - `Space`: Shoot

## Technical Details

### 1. Clock Drift Simulation
Each client initializes a `Clock` object with a random `drift_rate` (between -0.05% and +0.05%). This simulates hardware imperfections where local clocks run slightly faster or slower than the server's "true" time.

### 2. Clock Synchronization (Cristian's Algorithm)
- Clients periodically send a `SYNC_REQUEST` to the server.
- The server responds with its current time (`server_time`).
- The client calculates the Round Trip Time (RTT) and estimates the current server time as:
  `T_server_est = server_time + (RTT / 2)`
- The client updates its local clock offset to match this estimate.

### 3. Fairness & Action Ordering
- Every action sent by a client includes a timestamp from its synchronized local clock.
- The server places incoming actions into a **Priority Queue** ordered by these timestamps.
- A buffer time (`BUFFER_TIME = 0.1s`) is used to wait for straggling packets before processing actions. This ensures that an action with an earlier timestamp that arrives slightly late (due to latency) is still processed before a later action that arrived early.

## Expected Output
- You will see logs in the client terminals showing the calculated drift and the corrections applied by the sync algorithm (e.g., `Sync: RTT=0.002s, Correction=0.015s`).
- The server logs will show actions being queued and processed in timestamp order.
# Multiplayer-Game
