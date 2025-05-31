from typing import override

# If you need to import anything else, add it to the import below.
from aegis import (
    END_TURN,
    MOVE,
    SAVE_SURV,
    SEND_MESSAGE,
    SEND_MESSAGE_RESULT,
    TEAM_DIG,
    AgentCommand,
    AgentIDList,
    AgentID,
    World,
    Cell,
    Direction,
    Rubble,
    Survivor,
    Location,
    create_location, SLEEP,
)
from mas.agent import BaseAgent, Brain, AgentController
import heapq


class ExampleAgent(Brain):
    # Store any constants you want to define here
    # Example:
    NUM_AGENTS = 7
    ENERGY_THRESHOLD = 11

    def __init__(self) -> None:
        super().__init__()
        self._agent: AgentController = BaseAgent.get_agent()

        # Initalize any variables or data structures here
        # Some potentially useful suggestions:
        self._locs_with_survs_and_amount: dict[Location, int] = {}
        self._agent_tasks: dict[int, Location] = {}
        self._visited_locations: set[Location] = set()
        self._agent_locations: list[Location | None] = [None] * self.NUM_AGENTS
        self._current_goal: Location | None = None
        self._team_dig = False

    @override
    def handle_send_message_result(self, smr: SEND_MESSAGE_RESULT) -> None:
        # This runs whenever a message is recieved by this agent. Messages are recieved one round after they are sent.
        # Figure out some way to identify what the message is about/what info it contains, and process it accordingly.
        # smr.msg stores the string containing the message

        self._agent.log(f"SEND_MESSAGE_RESULT: {smr}")
        msg_list = smr.msg.split()
        world = self.get_world()

        if self._agent.get_agent_id().id == 1:
            # For leader

            if msg_list[0] == "STATUS":
                location_x = int(msg_list[1])
                location_y = int(msg_list[2])
                energy_level = int(msg_list[3])
                location = create_location(location_x, location_y)
                self._agent_locations[smr.from_agent_id.id - 1] = location

                # FOR CHECKING ENERGY FIX (AGENT STAYS PUT)
                if energy_level < self.ENERGY_THRESHOLD:
                    minimal_distance = float("inf")
                    charging_grid = None

                    for row in range(world.width):
                        for col in range(world.height):
                            grid_location = create_location(row, col)
                            cell = world.get_cell_at(grid_location)

                            if cell.is_charging_cell() and location.distance_to(grid_location) < minimal_distance:
                                minimal_distance = location.distance_to(grid_location)
                                charging_grid = grid_location

                    if charging_grid:
                        print(f"{smr.from_agent_id.id} has energy {energy_level}, sent to {charging_grid}")
                        message = f"MOVE {charging_grid.x} {charging_grid.y}"
                        self._agent.send(SEND_MESSAGE(AgentIDList([AgentID(smr.from_agent_id.id, 1)]), message))
                        self._agent_tasks[smr.from_agent_id.id] = charging_grid

            # For Leader
            elif msg_list[0] == "SAVED":
                location_x = int(msg_list[1])
                location_y = int(msg_list[2])
                energy_level = int(msg_list[3])
                location = create_location(location_x, location_y)
                self._agent_locations[smr.from_agent_id.id - 1] = location

                # FOR CHECKING ENERGY FIX (AGENT STAYS PUT)
                if energy_level <= self.ENERGY_THRESHOLD:
                    minimal_distance = float("inf")
                    charging_grid = None

                    for row in range(world.width):
                        for col in range(world.height):
                            grid_location = create_location(row, col)
                            cell = world.get_cell_at(location)

                            if cell.is_charging_cell() and location.distance_to(grid_location) < minimal_distance:
                                minimal_distance = location.distance_to(grid_location)
                                charging_grid = grid_location

                    if charging_grid is not None:
                        message = f"MOVE {charging_grid.x} {charging_grid.y}"
                        self._agent.send(SEND_MESSAGE(AgentIDList([AgentID(smr.from_agent_id.id, 1)]), message))
                        self._agent_tasks[smr.from_agent_id.id] = charging_grid

                if smr.from_agent_id.id in self._agent_tasks:
                    del self._agent_tasks[smr.from_agent_id.id]

            elif msg_list[0] == "HELP":
                location_x = int(msg_list[1])
                location_y = int(msg_list[2])
                agents_required = int(msg_list[3])
                energy_required = int(msg_list[4])
                agents_present = 0
                location = create_location(location_x, location_y)
                self._agent_locations[smr.from_agent_id.id - 1] = location

                for agent_id in range(1, self.NUM_AGENTS + 1):
                    agent_location = self._agent_locations[agent_id - 1]
                    if agent_location == location:
                        agents_present += 1

                print(f"Agents Present: {agents_present}")

                if agents_required == agents_present:
                    message = "DIG"

                    for agent_id in range(1, self.NUM_AGENTS + 1):
                        agent_location = self._agent_locations[agent_id - 1]
                        if agent_location == location:
                            self._agent.send(SEND_MESSAGE(AgentIDList([AgentID(agent_id, 1)]), message))

                else:
                    add_agents_required = agents_required - agents_present

                    for agents_sent in self._agent_tasks.keys():
                        goal_location = self._agent_tasks[agents_sent]
                        if goal_location == location and agents_sent != smr.from_agent_id.id:
                            add_agents_required -= 1

                    print(f"Agents Required: {agents_required}")
                    print(f"Additional Agents needed :{add_agents_required}")
                    idle_agents = []

                    for agent_id in range(1, self.NUM_AGENTS + 1):
                        if agent_id not in self._agent_tasks and agent_id != 1:
                            idle_agents.append(agent_id)

                    for i in range(len(idle_agents)):
                        minimal_distance = float("inf")
                        agent_sent = None

                        if add_agents_required == 0:
                            continue

                        for agent_id in idle_agents:
                            agent_location = self._agent_locations[agent_id - 1]
                            distance = agent_location.distance_to(location)

                            if distance < minimal_distance and self.a_star_path(agent_location,
                                                                                location) != Direction.CENTER:
                                minimal_distance = distance
                                agent_sent = agent_id

                        if agent_sent:
                            message = f"MOVE {location_x} {location_y}"
                            self._agent.send(SEND_MESSAGE(AgentIDList([AgentID(agent_sent, 1)]), message))
                            self._agent_tasks[agent_sent] = location
                            idle_agents.remove(agent_sent)
                            add_agents_required -= 1
                            print(f"Sent {agent_sent} to {location}")

            else:
                # A message was sent that doesn't match any of our known formats
                self._agent.log(f"Unknown message format: {smr.msg}")

        else:
            # For Followers
            if msg_list[0] == "MOVE":
                location_x = int(msg_list[1])
                location_y = int(msg_list[2])
                location = create_location(location_x, location_y)

                self._current_goal = location

            elif msg_list[0] == "DIG":
                self._team_dig = True

            else:
                # A message was sent that doesn't match any of our known formats
                self._agent.log(f"Unknown message format: {smr.msg}")

    @override
    def think(self) -> None:
        self._agent.log("Thinking")

        # Retrieve the current state of the world.
        world = self.get_world()
        if world is None:
            self.send_and_end_turn(MOVE(Direction.CENTER))
            return None

        # Fetch the cell at the agent’s current location. If the location is outside the world’s bounds,
        # return a default move action and end the turn.
        current_location = self._agent.get_location()
        current_cell = world.get_cell_at(current_location)
        if current_cell is None:
            self.send_and_end_turn(MOVE(Direction.CENTER))
            return None

        if self._agent.get_round_number() == 1:
            if self._agent.get_agent_id().id == 1:
                for row in range(world.width):
                    for col in range(world.height):
                        location = create_location(row, col)
                        cell = world.get_cell_at(location)

                        if cell.has_survivors:
                            self._locs_with_survs_and_amount[location] = 1

                return self.send_and_end_turn(MOVE(Direction.CENTER))
            else:
                message = f"STATUS {current_location.x} {current_location.y} {self._agent.get_energy_level()}"
                self._agent.send(SEND_MESSAGE(AgentIDList([AgentID(1, 1)]), message))

                # FOR CHECKING ENERGY FIX (AGENT STAYS PUT)
                if self._agent.get_energy_level() <= self.ENERGY_THRESHOLD:
                    minimal_distance = float("inf")
                    charging_grid = None

                    for row in range(world.width):
                        for col in range(world.height):
                            grid_location = create_location(row, col)
                            cell = world.get_cell_at(grid_location)

                            if cell.is_charging_cell() and current_location.distance_to(
                                    grid_location) < minimal_distance:
                                minimal_distance = current_location.distance_to(grid_location)
                                charging_grid = grid_location

                    if charging_grid:
                        message = f"STATUS {charging_grid.x} {charging_grid.y} {self._agent.get_energy_level()}"
                        self._agent.send(SEND_MESSAGE(AgentIDList([AgentID(1, 1)]), message))
                        self._current_goal = charging_grid
                        next_direction = self.a_star_path(self._agent.get_location(), charging_grid)
                        return self.send_and_end_turn(MOVE(next_direction))

        if self._agent.get_agent_id().id == 1:

            idle_agents = []

            for row in range(world.width):
                for col in range(world.height):
                    location = create_location(row, col)
                    cell = world.get_cell_at(location)

                    if cell.has_survivors and location not in self._locs_with_survs_and_amount:
                        self._locs_with_survs_and_amount[location] = 1

            for agent_id in range(1, self.NUM_AGENTS + 1):
                if agent_id not in self._agent_tasks and agent_id != 1:
                    idle_agents.append(agent_id)

            if self._locs_with_survs_and_amount and idle_agents:

                for agent_id in idle_agents:
                    minimal_distance = float("inf")
                    next_goal = None
                    agent_sent = None
                    for goal in self._locs_with_survs_and_amount.keys():
                        if self._agent_locations[agent_id - 1].distance_to(
                                goal) < minimal_distance and self.a_star_path(self._agent_locations[agent_id - 1],
                                                                              goal) != Direction.CENTER:
                            agent_sent = agent_id
                            minimal_distance = self._agent_locations[agent_id - 1].distance_to(goal)
                            next_goal = goal

                    if next_goal and agent_sent and next_goal not in self._agent_tasks.values():
                        del self._locs_with_survs_and_amount[next_goal]
                        message = f"MOVE {next_goal.x} {next_goal.y}"
                        self._agent.send(SEND_MESSAGE(AgentIDList([AgentID(agent_sent, 1)]), message))
                        self._agent_tasks[agent_id] = next_goal
                        print(f"Sent {agent_sent} to {next_goal}")

            return self.send_and_end_turn(MOVE(Direction.CENTER))

        else:
            print(f"{self._agent.get_agent_id().id} has energy {self._agent.get_energy_level()}")

            message = f"STATUS {current_location.x} {current_location.y} {self._agent.get_energy_level()}"
            self._agent.send(SEND_MESSAGE(AgentIDList([AgentID(1, 1)]), message))

            # FOR CHECKING ENERGY FIX (AGENT STAYS PUT)
            if self._agent.get_energy_level() <= self.ENERGY_THRESHOLD:
                minimal_distance = float("inf")
                charging_grid = None

                for row in range(world.width):
                    for col in range(world.height):
                        grid_location = create_location(row, col)
                        cell = world.get_cell_at(grid_location)

                        if cell.is_charging_cell() and current_location.distance_to(grid_location) < minimal_distance:
                            minimal_distance = current_location.distance_to(grid_location)
                            charging_grid = grid_location

                if charging_grid:
                    message = f"STATUS {charging_grid.x} {charging_grid.y} {self._agent.get_energy_level()}"
                    self._agent.send(SEND_MESSAGE(AgentIDList([AgentID(1, 1)]), message))
                    self._current_goal = charging_grid
                    next_direction = self.a_star_path(self._agent.get_location(), charging_grid)
                    return self.send_and_end_turn(MOVE(next_direction))

            if self._current_goal:
                if self._agent.get_location() == self._current_goal:
                    top_layer = current_cell.get_top_layer()
                    if isinstance(top_layer, Survivor):
                        message = f"SAVED {current_location.x} {current_location.y} {self._agent.get_energy_level()}"
                        self._agent.send(SEND_MESSAGE(AgentIDList([AgentID(1, 1)]), message))
                        self._current_goal = None
                        return self.send_and_end_turn(SAVE_SURV())

                    elif isinstance(top_layer, Rubble):
                        agents_required = top_layer.remove_agents
                        energy_required = top_layer.remove_energy

                        if agents_required > 1:
                            if self._team_dig:
                                self._team_dig = False
                                return self.send_and_end_turn(TEAM_DIG())
                            else:
                                message = f"HELP {current_location.x} {current_location.y} {agents_required} {energy_required}"
                                self._agent.send(SEND_MESSAGE(AgentIDList([AgentID(1, 1)]), message))
                                return self.send_and_end_turn(MOVE(Direction.CENTER))

                        else:
                            return self.send_and_end_turn(TEAM_DIG())

                    elif current_cell.is_charging_cell():
                        return self.send_and_end_turn(SLEEP())

                else:
                    print(self._agent.get_energy_level())
                    next_direction = self.a_star_path(current_location, self._current_goal)
                    return self.send_and_end_turn(MOVE(next_direction))

        return self.send_and_end_turn(MOVE(Direction.CENTER))

    # Additional logic can be added here (or anywhere), such as choosing which direction to move to based on lots of different factors!
    # You can make decisions using data you have learned through messages and stored in your data structures above
    # e.g. if you are the leader, you can find the closest agent to a survivor and tell that agent to go save them

    # Default action: Move the agent north if no other specific conditions are met. (you probably never want your code to reach here)

    def send_and_end_turn(self, command: AgentCommand):
        """Send a command and end your turn."""
        self._agent.log(f"SENDING {command}")
        self._agent.send(command)
        self._agent.send(END_TURN())

    def a_star_path(self, start_location: Location, goal_location: Location) -> Direction:

        if start_location == goal_location:
            return Direction.CENTER

        to_visit = []
        world = self.get_world()
        visited = [[False for y in range(world.height)] for x in range(world.width)]

        heuristic = self.chebyshev_distance(start_location, goal_location)
        heapq.heappush(to_visit, (heuristic, [start_location]))

        while len(to_visit) > 0:
            next_cell_details = heapq.heappop(to_visit)
            next_path = next_cell_details[1]
            next_location = next_path[-1]
            current_distance = next_cell_details[0] - self.chebyshev_distance(next_location, goal_location)
            next_cell = world.get_cell_at(next_location)

            if visited[next_location.x][next_location.y]:
                continue

            visited[next_location.x][next_location.y] = True

            if next_location == goal_location:
                if len(next_path) > 1:
                    return start_location.direction_to(next_path[1])
                else:
                    return Direction.CENTER

            for direction in Direction:

                neighbour_location = next_location.add(direction)
                neighbour_cell = world.get_cell_at(neighbour_location)

                if neighbour_cell is None:
                    continue

                if neighbour_cell.is_fire_cell() or neighbour_cell.is_killer_cell():
                    continue

                if not visited[neighbour_location.x][neighbour_location.y]:
                    heuristic = self.chebyshev_distance(neighbour_location, goal_location)
                    move_cost = world.get_cell_at(neighbour_location).move_cost

                    heapq.heappush(to_visit,
                                   (current_distance + heuristic + move_cost, next_path[:] + [neighbour_location]))
                    self._visited_locations.add(neighbour_location)

        return Direction.CENTER

    def chebyshev_distance(self, location1, location2):
        return abs(location1.x - location2.x) + abs(location1.y - location2.y)
