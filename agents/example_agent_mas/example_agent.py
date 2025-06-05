import math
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
from aegis.common.world.agent import Agent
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
        self._agent_tasks : dict[int, Location] = {}
        self._visited_locations: set[Location] = set()
        self._agent_locations: list[Location | None] = [None] * self.NUM_AGENTS
        self._current_goal: Location | None = None
        self._team_dig = False

        self._leader_id = 1
        self._heard_from_leader = False

    @override
    def handle_send_message_result(self, smr: SEND_MESSAGE_RESULT) -> None:
        # This runs whenever a message is recieved by this agent. Messages are recieved one round after they are sent.
        # Figure out some way to identify what the message is about/what info it contains, and process it accordingly.
        # smr.msg stores the string containing the message

        self._agent.log(f"SEND_MESSAGE_RESULT: {smr}")
        msg_list = smr.msg.split()
        world = self.get_world()

        if msg_list[0] == "STATUS":
            location_x = int(msg_list[1])
            location_y = int(msg_list[2])
            energy_level = int(msg_list[3])
            location = create_location(location_x, location_y)
            self._agent_locations[smr.from_agent_id.id - 1] = location

        elif msg_list[0] == "SAVED":
            location_x = int(msg_list[1])
            location_y = int(msg_list[2])
            energy_level = int(msg_list[3])
            location = create_location(location_x, location_y)

            self._agent_locations[smr.from_agent_id.id - 1] = location
            self._locs_with_survs_and_amount[location] = 0

        elif msg_list[0] == "HELP":
            location_x = int(msg_list[1])
            location_y = int(msg_list[2])
            agents_required = int(msg_list[3])
            energy_required = int(msg_list[4])

            location = create_location(location_x, location_y)
            self._agent_locations[smr.from_agent_id.id - 1] = location
            agents_present = []

            for agent_id in range(1, self.NUM_AGENTS+1):
                agent_location = self._agent_locations[agent_id-1]
                if agent_location == location:
                    agents_present.append(agent_id)

            if len(agents_present) < agents_required:
                additional_agents_required = agents_required - len(agents_present)

                # Calculates the agents already sent to this location
                for agent_id in self._agent_tasks.keys():
                    grid_location = self._agent_tasks[agent_id]
                    if grid_location == location and smr.from_agent_id.id != agent_id:
                        additional_agents_required -= 1

                idle_agents = []
                for agent_id in range(2, self.NUM_AGENTS+1):
                    if agent_id not in self._agent_tasks and agent_id != smr.from_agent_id.id:
                        idle_agents.append(agent_id)

                for i in range(len(idle_agents)):
                    minimal_distance = float("inf")
                    agent_sent = None

                    if additional_agents_required == 0:
                        continue

                    for agent_id in idle_agents:
                        agent_location = self._agent_locations[agent_id - 1]
                        distance = self.distance_to(agent_location, location)

                        if minimal_distance > distance:
                            minimal_distance = distance
                            agent_sent = agent_id

                    if agent_sent:
                        message = f"MOVE {location.x} {location.y}"
                        self._agent.send(SEND_MESSAGE(AgentIDList([AgentID(agent_sent,1)]), message))
                        self._agent_tasks[agent_sent] = location
                        idle_agents.remove(agent_sent)
                        additional_agents_required -= 1
                        print(f"Sent {agent_sent} to {location} for help")

        elif msg_list[0] == "MOVE":
            location_x = int(msg_list[1])
            location_y = int(msg_list[2])
            location = create_location(location_x, location_y)
            self._current_goal = location

        elif msg_list[0] == "STATUS_UPDATE":

            self._heard_from_leader = True

            parts = smr.msg.split("|")
            self._leader_id = int(parts[1])

            # TASKS section
            tasks = parts[2].strip()
            self._agent_tasks.clear()
            if tasks:
                for pair in tasks.split(";"):
                    agent_id_str, loc_str = pair.split(":")
                    x, y = map(int, loc_str.split(","))
                    self._agent_tasks[int(agent_id_str)] = create_location(x, y)

            # SURVS section
            survs = parts[3].strip()
            self._locs_with_survs_and_amount.clear()
            if survs:
                for entry in survs.split(";"):
                    loc_str, count_str = entry.split(":")
                    x, y = map(int, loc_str.split(","))
                    self._locs_with_survs_and_amount[create_location(x, y)] = int(count_str)

            # LOCS section
            locs = parts[4].strip()
            for entry in locs.split(";"):
                agent_id_str, loc_str = entry.split(":")
                agent_id = int(agent_id_str)

                if loc_str == "None":
                    self._agent_locations[agent_id] = None
                else:
                    x, y = map(int, loc_str.split(","))
                    self._agent_locations[agent_id] = create_location(x, y)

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
        self._agent_locations[self._agent.get_agent_id().id - 1] = current_location
        current_cell = world.get_cell_at(current_location)
        if current_cell is None:
            self.send_and_end_turn(MOVE(Direction.CENTER))
            return None

        if self._agent.get_round_number() > 1 and self._agent.get_agent_id().id != self._leader_id:
            if not self._heard_from_leader:
                print(f"Leader {self._leader_id} unresponsive.")
                self._leader_id += 1
                print(f"Agent {self._leader_id} taking over.")

        if self._agent.get_round_number() == 1:

            for row in range(world.width):
                for col in range(world.height):
                    grid_location = create_location(row, col)
                    grid_cell = world.get_cell_at(grid_location)

                    if grid_cell.has_survivors:
                        self._locs_with_survs_and_amount[grid_location] = 1

            message = f"STATUS {current_location.x} {current_location.y} {self._agent.get_energy_level()}"
            self._agent.send(SEND_MESSAGE(AgentIDList(), message))

            if self._agent.get_agent_id().id == self._leader_id:
                return self.send_and_end_turn(MOVE(Direction.CENTER))

        if self._agent.get_agent_id().id == self._leader_id:

            self._agent_tasks.clear()

            if self._locs_with_survs_and_amount:

                tasks = []
                occupied_agents = []
                task_taken = []

                for agent_id in range(2, self.NUM_AGENTS+1):
                    for goal in self._locs_with_survs_and_amount.keys():
                        num_of_survs = self._locs_with_survs_and_amount[goal]
                        agent_location = self._agent_locations[agent_id-1]
                        is_reachable,_ = self.a_star_path(agent_location, goal)

                        if num_of_survs == 0 or goal in self._agent_tasks.values():
                            continue

                        if is_reachable:
                            distance = self.distance_to(agent_location, goal)
                            heapq.heappush(tasks, (distance, agent_id, goal))

                while tasks:
                    distance, agent_id, goal = heapq.heappop(tasks)
                    if agent_id not in occupied_agents and goal not in task_taken:
                        message = f"MOVE {goal.x} {goal.y}"
                        self._agent.send(SEND_MESSAGE(AgentIDList([AgentID(agent_id, 1)]), message))
                        self._agent_tasks[agent_id] = goal
                        occupied_agents.append(agent_id)
                        task_taken.append(goal)
                        print(f"Sent {agent_id} to {goal}")

            return self.send_and_end_turn(MOVE(Direction.CENTER))

        else:
            message = f"STATUS {current_location.x} {current_location.y} {self._agent.get_energy_level()}"
            self._agent.send(SEND_MESSAGE(AgentIDList(), message))

            if self.get_cheapest_survivor(world, current_location) is not None:

                _, energy_cost = self.a_star_path(current_location, self.get_cheapest_survivor(world, current_location))
                print(f"Current Energy: {self._agent.get_energy_level()}")
                print(f"Energy Cost: {energy_cost}")

                if self._agent.get_energy_level() < energy_cost:
                    if current_cell.is_charging_cell():
                        return self.send_and_end_turn(SLEEP())
                    else:
                        charging_cell = self.get_nearest_charging_cell(world, current_location)
                        if charging_cell is not None:
                            next_direction,_ = self.a_star_path(current_location, charging_cell)
                            return self.send_and_end_turn(MOVE(next_direction))

            if self._visited_locations:
                previous_location = self._visited_locations.pop()
                previous_cell = world.get_cell_at(previous_location)
                if not previous_cell.has_survivors:
                    message = f"SAVED {previous_location.x} {previous_location.y} {self._agent.get_energy_level()}"
                    self._agent.send(SEND_MESSAGE(AgentIDList(), message))

            print(f"Agent {self._agent.get_agent_id().id} has task {self._current_goal}")

            if current_cell.has_survivors:
                top_layer = current_cell.get_top_layer()

                if isinstance(top_layer, Rubble):
                    agents_required = top_layer.remove_agents
                    energy_required = top_layer.remove_energy
                    agents_present = current_cell.agent_id_list.size()

                    if agents_required > 1:
                        if agents_present >= agents_required:
                            return self.send_and_end_turn(TEAM_DIG())

                    else:
                        return self.send_and_end_turn(TEAM_DIG())

            if self._current_goal:
                if world.get_cell_at(self._current_goal).has_survivors or world.get_cell_at(self._current_goal).is_charging_cell():

                    if current_location == self._current_goal:
                        top_layer = current_cell.get_top_layer()

                        if isinstance(top_layer, Survivor):
                            self._visited_locations.add(current_location)
                            return self.send_and_end_turn(SAVE_SURV())

                        elif isinstance(top_layer, Rubble):
                            agents_required = top_layer.remove_agents
                            energy_required = top_layer.remove_energy
                            agents_present = current_cell.agent_id_list.size()

                            if agents_required > 1:

                                if agents_present >= agents_required:
                                    return self.send_and_end_turn(TEAM_DIG())

                                else:
                                    message = f"HELP {current_location.x} {current_location.y} {agents_required} {energy_required}"
                                    self._agent.send(SEND_MESSAGE(AgentIDList([AgentID(self._leader_id, 1)]), message))
                                    return self.send_and_end_turn(MOVE(Direction.CENTER))

                            else:
                                return self.send_and_end_turn(TEAM_DIG())

                        elif current_cell.is_charging_cell():
                            return self.send_and_end_turn(SLEEP())

                    else:

                        if self.get_cheapest_survivor(world, current_location) is not None:
                            _, energy_cost = self.a_star_path(current_location, self.get_cheapest_survivor(world, current_location))

                            if self._agent.get_energy_level() < energy_cost:
                                charging_cell = self.get_nearest_charging_cell(world, current_location)
                                if charging_cell:
                                    next_direction,_ = self.a_star_path(current_location, charging_cell)
                                    return self.send_and_end_turn(MOVE(next_direction))
                                else:
                                    next_direction,_ = self.a_star_path(current_location, self._current_goal)
                                    return self.send_and_end_turn(MOVE(next_direction))

                        next_direction,_ = self.a_star_path(current_location, self._current_goal)
                        return self.send_and_end_turn(MOVE(next_direction))
                else:

                    tasks = []
                    occupied_agents = []
                    task_taken = []

                    for goal in self._locs_with_survs_and_amount.keys():
                        num_of_survs = self._locs_with_survs_and_amount[goal]
                        is_reachable,_ = self.a_star_path(current_location, goal)
                        goal_cell = world.get_cell_at(goal)

                        if num_of_survs == 0 or goal in self._agent_tasks.values() or not goal_cell.has_survivors:
                            continue

                        if is_reachable:
                            distance = self.distance_to(current_location, goal)
                            heapq.heappush(tasks, (distance, self._agent.get_agent_id().id, goal))

                    while tasks:
                        distance, agent_id, goal = heapq.heappop(tasks)
                        if agent_id not in occupied_agents and goal not in task_taken:
                            message = f"MOVE {goal.x} {goal.y}"
                            self._agent.send(SEND_MESSAGE(AgentIDList([AgentID(agent_id, 1)]), message))
                            self._agent_tasks[agent_id] = goal
                            occupied_agents.append(agent_id)
                            task_taken.append(goal)
                            self._current_goal = goal
                            print(f"Reassigned {agent_id} to {goal}")

                    if self._current_goal:
                        next_direction,_ = self.a_star_path(current_location, self._current_goal)
                        return self.send_and_end_turn(MOVE(next_direction))
                    else:
                        return self.send_and_end_turn(MOVE(Direction.CENTER))

            else:

                return self.send_and_end_turn(MOVE(Direction.CENTER))

        return self.send_and_end_turn(MOVE(Direction.CENTER))


    # Additional logic can be added here (or anywhere), such as choosing which direction to move to based on lots of different factors!
        # You can make decisions using data you have learned through messages and stored in your data structures above
        # e.g. if you are the leader, you can find the closest agent to a survivor and tell that agent to go save them


        # Default action: Move the agent north if no other specific conditions are met. (you probably never want your code to reach here)

    def send_and_end_turn(self, command: AgentCommand):

        if self._agent.get_agent_id().id == self._leader_id:
            game_state_message = self.encode_game_state()
            for agent_id in range(1, self.NUM_AGENTS + 1):
                if agent_id != self._agent.get_agent_id().id:
                    self._agent.send(SEND_MESSAGE(AgentIDList([AgentID(agent_id, 1)]), game_state_message))

        self._heard_from_leader = False

        """Send a command and end your turn."""
        self._agent.log(f"SENDING {command}")
        self._agent.send(command)
        self._agent.send(END_TURN())

    def a_star_path(self, start_location: Location, goal_location: Location) -> tuple:

        if start_location == goal_location:
            return (Direction.CENTER, 0)

        to_visit =  []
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
                    return (start_location.direction_to(next_path[1]), current_distance + world.get_cell_at(start_location).move_cost)
                else:
                    return (Direction.CENTER, current_distance + world.get_cell_at(start_location).move_cost)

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

                    heapq.heappush(to_visit, (current_distance + heuristic + move_cost, next_path[:] + [neighbour_location]))

        return (None, 0)

    def chebyshev_distance(self, location1, location2):
        return max(abs(location1.x - location2.x), abs(location1.y - location2.y))

    def distance_to(self, start_location: Location, goal_location) -> int:
        return max(abs(start_location.x - goal_location.x), abs(start_location.y - goal_location.y))

    def get_nearest_charging_cell(self, world: World, current_location: Location) -> Location:
        min_distance = float("inf")
        charging_cell = None

        for row in range(world.height):
            for col in range(world.width):
                cell = world.get_cell_at(create_location(row, col))
                if cell.is_charging_cell():
                    distance_to_cell = self.distance_to(current_location, current_location)
                    if distance_to_cell < min_distance:
                        min_distance = distance_to_cell
                        charging_cell = cell

        if charging_cell is None:
            return None

        return charging_cell.location

    def get_cheapest_survivor (self, world: World, current_location: Location) -> Location:

        tasks = []
        occupied_agents = []
        task_taken = []

        for goal in self._locs_with_survs_and_amount.keys():
            num_of_survs = self._locs_with_survs_and_amount[goal]
            is_reachable = self.a_star_path(current_location, goal)
            goal_cell = world.get_cell_at(goal)

            if num_of_survs == 0 or goal in self._agent_tasks.values() or not goal_cell.has_survivors:
                continue

            if is_reachable:
                distance = self.distance_to(current_location, goal)
                heapq.heappush(tasks, (distance, self._agent.get_agent_id().id, goal))

        while tasks:
            distance, agent_id, goal = heapq.heappop(tasks)
            if agent_id not in occupied_agents and goal not in task_taken:
                return goal

        return None

    def encode_game_state(self) -> str:

        tasks = ""
        for agent_id, location in self._agent_tasks.items():
            tasks += f"{agent_id}:{location.x},{location.y};"
        if tasks.endswith(";"):
            tasks = tasks[:-1]

        survs = ""
        for loc, count in self._locs_with_survs_and_amount.items():
            survs += f"{loc.x},{loc.y}:{count};"
        if survs.endswith(";"):
            survs = survs[:-1]

        locs = ""
        for i, loc in enumerate(self._agent_locations):
            if loc:
                locs += f"{i}:{loc.x},{loc.y};"
            else:
                locs += f"{i}:None;"
        if locs.endswith(";"):
            locs = locs[:-1]

        return f"STATUS_UPDATE |{self._leader_id}|{tasks}|{survs}|{locs}"
