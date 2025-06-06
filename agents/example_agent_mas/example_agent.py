# ------------------------------------------------------------
# example_agent.py
# Name: Puneet Dhawan (30205304), Natesh Oad (30204200), Anmoldeep Gill (30204965), Jaimie Marchuk (30112841)
# Date: June 05, 2025
# Course: CPSC 383
# Semester: Spring 2025
# Group Number: 8
# ------------------------------------------------------------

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
        self._locs_with_survs_and_amount: dict[Location, int] = {} # Records the Survivors locations, and the number of survivors on a cell
        self._agent_tasks : dict[int, Location] = {} # Records the task that an agent has, storing the location of the task, and the agent id doing the task
        self._visited_locations: set[Location] = set() # Tracks locations that have been visited by agents.
        self._agent_locations: list[Location | None] = [None] * self.NUM_AGENTS # Records the current location of the agents
        self._current_goal: Location | None = None # Holds the location of the goal
        self._alive_agents = [False] * self.NUM_AGENTS # Records a boolean list of whether an agent in the agentIDlist is dead or alive
        self._help_agents : dict[int, Location] = {} # Records a dictionary of agents going to help, recording the Agent ID and goal location

        self._leader_id = 1 # Assigns Agent ID 1 as the Leader initially

    @override
    def handle_send_message_result(self, smr: SEND_MESSAGE_RESULT) -> None:
        """Handles the message sent by agents, and processes their message to update world state"""
        # This runs whenever a message is recieved by this agent. Messages are recieved one round after they are sent.
        # Figure out some way to identify what the message is about/what info it contains, and process it accordingly.
        # smr.msg stores the string containing the message

        #splits given message by each space
        self._agent.log(f"SEND_MESSAGE_RESULT: {smr}")
        msg_list = smr.msg.split()
        world = self.get_world()

        #If a status message is sent, then the rest of the message will be parsed, infomation such as agent location and whether an agent is alive will be learned.
        if msg_list[0] == "STATUS":
            location_x = int(msg_list[1])
            location_y = int(msg_list[2])
            energy_level = int(msg_list[3])
            location = create_location(location_x, location_y)
            self._agent_locations[smr.from_agent_id.id - 1] = location # Agents current location is updated
            self._alive_agents[smr.from_agent_id.id - 1] = True #Once Status message is recieved, the agent will be set as alive

        #If a saved message is sent, then the rest of the message will be parsed. Message will delete the location of survivors as the survivor has been saved.
        elif msg_list[0] == "SAVED":
            location_x = int(msg_list[1])
            location_y = int(msg_list[2])
            energy_level = int(msg_list[3])
            location = create_location(location_x, location_y)
            self._agent_locations[smr.from_agent_id.id - 1] = location # Agents current location is updated
            self._locs_with_survs_and_amount[location] = 0 #Survivor location is removed, once the survivor is saved and the saved message is sent

        #If a help message is sent, then the rest of the message will be parsed. This will inform the rest that help is needed inorder to dig rubble with more than 1 agent requirement.
        #Information such as location of help, number of agents needed and sent will be utilized to assign help
        elif msg_list[0] == "HELP":
            location_x = int(msg_list[1])
            location_y = int(msg_list[2])
            agents_required = int(msg_list[3])
            energy_required = int(msg_list[4])
            location = create_location(location_x, location_y)
            self._agent_locations[smr.from_agent_id.id - 1] = location # Agents current location is updated
            agents_present = [] #list to hold agents that are present for help, during sitituons like rubble digging

            #Gets all agent current location and if there current location is on the rubble or goal location, then that agent is added to the agent present list
            for agent_id in range(1, self.NUM_AGENTS+1):
                agent_location = self._agent_locations[agent_id-1]
                if agent_location == location:
                    agents_present.append(agent_id)

            #if agents present are less than the agents required to clear the issue, then it is calculated how many more agents are required
            if len(agents_present) < agents_required:
                additional_agents_required = agents_required - len(agents_present)

                # Calculates the agents already sent to this location, this will be subtracted with the additional agents required
                for agent_id in self._agent_tasks.keys():
                    grid_location = self._agent_tasks[agent_id]
                    if grid_location == location and smr.from_agent_id.id != agent_id:
                        additional_agents_required -= 1

                idle_agents = []
                for agent_id in range(1, self.NUM_AGENTS+1):

                    if not self._alive_agents[agent_id-1]: #skips dead agents
                        continue

                    if agent_id != smr.from_agent_id.id: 
                        idle_agents.append(agent_id)

                #Assign the closest idle agents to the help location.
                for i in range(len(idle_agents)):
                    minimal_distance = float("inf")
                    agent_sent = None

                    if additional_agents_required == 0: #if no more agents are required for location, this loop is skipped
                        continue

                    #All agents are checked whether they are idle, checks there distance to the help location, and then whoever is closest is the agent id choosen to be sent            
                    for agent_id in idle_agents: 
                        agent_location = self._agent_locations[agent_id - 1]
                        distance = self.distance_to(agent_location, location)

                        if minimal_distance > distance: 
                            minimal_distance = distance 
                            agent_sent = agent_id

                    # Sends the agent to the help location by sending a move message, removes the agent sent from idle agents and decreasing the agents required for rubble by 1.
                    if agent_sent:
                        message = f"MOVE {location.x} {location.y}"
                        self._agent.send(SEND_MESSAGE(AgentIDList([AgentID(agent_sent,1)]), message))
                        self._help_agents[agent_sent] = location
                        idle_agents.remove(agent_sent) 
                        additional_agents_required -= 1
                        print(f"Sent {agent_sent} to {location} for help")

        #If a move message is sent, then the rest of the message will be parsed. Information will be given to set a goal location to move towards.
        elif msg_list[0] == "MOVE":
            location_x = int(msg_list[1])
            location_y = int(msg_list[2])
            location = create_location(location_x, location_y)
            self._current_goal = location 

        #If a sent message is sent, then the rest of the message will be parsed. Assigns that an agent is sent to the given location. 
        elif msg_list[0] == "SENT":
            agent_sent = int(msg_list[1])
            location_x = int(msg_list[2])
            location_y = int(msg_list[3])
            location = create_location(location_x, location_y)
            self._agent_tasks[agent_sent] = location

        else:
            # A message was sent that doesn't match any of our known formats
            self._agent.log(f"Unknown message format: {smr.msg}")

    @override
    def think(self) -> None:
        """Determines the next course of action for the agent given the current state of the world"""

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

        # Check if the leader is alive, otherwise reassign one of the followers as the leader
        self.check_leader_status()

        # On the first round, initialize the world and have all agents send in their location (through messages0
        if self._agent.get_round_number() == 1:

            self.initialize_world(world)
            self.send_status_message(current_location)

        # Check if the current agent is the leader, then assign the tasks to followers
        if self._agent.get_agent_id().id == self._leader_id:

            # Leader sends in a status message (in the event that the leader dies, other agents have agent info)
            self.send_status_message(current_location)

            # Clear the previously given tasks (new ones will be assigned based on distance)
            self._agent_tasks.clear()

            # Check if the dictionary with survivor location is populated, then assign new tasks
            if self._locs_with_survs_and_amount:

                self.leader_assign_tasks()

        else:
            # Below code is for followers (note the leader does act as a follower as well)

            # Send status a message to alert all agent's of their location
            self.send_status_message(current_location)

        # Check if the closest survivor is present (least move cost)
        if self.get_cheapest_survivor(world, current_location) is not None:

            # Retrieve the energy cost of the cheapest survivor
            _, energy_cost = self.a_star_path(current_location, self.get_cheapest_survivor(world, current_location))

            # Check if the agent has enough energy to save the closest survivor
            if self._agent.get_energy_level() < energy_cost:

                # If the current cell is charging, send agent to sleep to gain energy
                if current_cell.is_charging_cell():
                    self._alive_agents = [False] * self.NUM_AGENTS
                    return self.send_and_end_turn(SLEEP())
                else:

                    # Send agent to the closest charging station on the map
                    charging_cell = self.get_nearest_charging_cell(world, current_location)
                    if charging_cell is not None:
                        next_direction,_ = self.a_star_path(current_location, charging_cell)
                        self._alive_agents = [False] * self.NUM_AGENTS
                        return self.send_and_end_turn(MOVE(next_direction))

        # Check if the previous cell with a survivor has been saved, send message to leader
        self.check_surv_save(world)

        # If the agent is on top of cell with a survivor, save/dig the current location
        self.current_cell_action(current_location, current_cell)

        # Check if the agent has a goal assigned to it
        if self._current_goal:

            # Check if the current goal is either has survivors or is a charging cell
            if world.get_cell_at(self._current_goal).has_survivors or world.get_cell_at(self._current_goal).is_charging_cell():

                # If the agent has arrived at the goal, check the cell and either save/dig/sleep
                if current_location == self._current_goal:
                    if self.handle_at_goal(current_location, current_cell):
                        return None

                else:

                    # Check if the agent has enough energy to save the closest survivor
                    if self.get_cheapest_survivor(world, current_location) is not None:

                        # Retrieve the energy cost from the closest agent
                        _, energy_cost = self.a_star_path(current_location, self.get_cheapest_survivor(world, current_location))

                        # If the energy it takes is greater than what the agent has, continue to charging grid
                        if self._agent.get_energy_level() < energy_cost:
                            charging_cell = self.get_nearest_charging_cell(world, current_location)

                            # Send agent to the closest charging grid
                            if charging_cell:
                                next_direction,_ = self.a_star_path(current_location, charging_cell)
                                self._alive_agents = [False] * self.NUM_AGENTS
                                return self.send_and_end_turn(MOVE(next_direction))

                            # Otherwise, send the agent to the goal (no charging grid, agent will die)
                            else:
                                next_direction,_ = self.a_star_path(current_location, self._current_goal)
                                self._alive_agents = [False] * self.NUM_AGENTS
                                return self.send_and_end_turn(MOVE(next_direction))

                    # Otherwise continue to the goal if it has enough energy
                    next_direction,_ = self.a_star_path(current_location, self._current_goal)
                    self._alive_agents = [False] * self.NUM_AGENTS
                    return self.send_and_end_turn(MOVE(next_direction))
            else:

                # If the current goal has no survivors (saved by other agents), then assign task to agent
                self.self_assign_goal(world)

                # If there is a self assigned task, continue to the next location
                if self._current_goal:
                    next_direction, _ = self.a_star_path(current_location, self._current_goal)
                    self._alive_agents = [False] * self.NUM_AGENTS
                    return self.send_and_end_turn(MOVE(next_direction))

                # Otherwise, wait for the next round for the leader to assign tasks
                else:
                    return self.send_and_end_turn(MOVE(Direction.CENTER))

        # Otherwise stay put, wait for leader to assign new tasks
        else:
            self._alive_agents = [False] * self.NUM_AGENTS
            return self.send_and_end_turn(MOVE(Direction.CENTER))

        # If no behaviour is matched with the above conditions, agent is directed to stay put.
        self._alive_agents = [False] * self.NUM_AGENTS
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

    # A* pathfinding algorithm that returns the direction and total energy cost to reach the goal location
    def a_star_path(self, start_location: Location, goal_location: Location) -> tuple:
        """Determines the shortest path using A-Star Algorithm between a start and goal location."""

        # If already at the goal, return CENTER direction with 0 cost
        if start_location == goal_location:
            return (Direction.CENTER, 0)

        to_visit = []  # Priority queue of (estimated_cost, path)
        world = self.get_world()
        visited = [[False for y in range(world.height)] for x in
                   range(world.width)]  # Track visited cells to avoid revisiting

        # Initial heuristic estimate from start to goal
        heuristic = self.chebyshev_distance(start_location, goal_location)
        heapq.heappush(to_visit, (heuristic, [start_location]))  # Start path with start_location

        # Main loop: continue while there are paths to explore
        while len(to_visit) > 0:
            next_cell_details = heapq.heappop(to_visit)  # Get path with lowest estimated cost
            next_path = next_cell_details[1]
            next_location = next_path[-1]  # Current cell being explored

            # Cost accumulated so far (minus heuristic)
            current_distance = next_cell_details[0] - self.chebyshev_distance(next_location, goal_location)
            next_cell = world.get_cell_at(next_location)

            # Skip if already visited
            if visited[next_location.x][next_location.y]:
                continue

            visited[next_location.x][next_location.y] = True

            # If reached goal, compute total movement cost and return direction
            if next_location == goal_location:
                total_move_cost = 0
                for location in next_path[1:]:  # Skip start location
                    cell = world.get_cell_at(location)
                    if cell:
                        total_move_cost += cell.move_cost
                        if cell.has_survivors:
                            total_move_cost += 1  # Extra cost to move through survivor cell

                if len(next_path) > 1:
                    return (start_location.direction_to(next_path[1]), total_move_cost)
                else:
                    return (Direction.CENTER, total_move_cost)

            # Explore all neighboring directions
            for direction in Direction:

                neighbour_location = next_location.add(direction)
                neighbour_cell = world.get_cell_at(neighbour_location)

                # Skip invalid cells
                if neighbour_cell is None:
                    continue

                # Skip dangerous cells
                if neighbour_cell.is_fire_cell() or neighbour_cell.is_killer_cell():
                    continue

                # Add unvisited neighbor to queue with updated cost
                if not visited[neighbour_location.x][neighbour_location.y]:
                    heuristic = self.chebyshev_distance(neighbour_location, goal_location)
                    move_cost = world.get_cell_at(neighbour_location).move_cost

                    heapq.heappush(to_visit,
                                   (current_distance + heuristic + move_cost, next_path[:] + [neighbour_location]))
        # No path found to goal
        return (None, 0)

    # Utilizing Chebyshev distance as the heuristic, as it works for equally for all 8 directions.
    def chebyshev_distance(self, location1, location2):
        """Chebyshev distance between two locations (used as a heuristic).)"""
        return max(abs(location1.x - location2.x), abs(location1.y - location2.y))

    # Helper Method, essentially doing the same as chebyshev
    def distance_to(self, start_location: Location, goal_location) -> int:
        """Determines the x,y distance between two locations."""
        return max(abs(start_location.x - goal_location.x), abs(start_location.y - goal_location.y))


    def get_nearest_charging_cell(self, world: World, current_location: Location) -> Location:
        """Finds the nearest charging cell in the world."""
        min_distance = float("inf")
        charging_cell = None

        # Loop through all cells in the world to find nearest charging cell
        for row in range(world.height):
            for col in range(world.width):
                cell = world.get_cell_at(create_location(row, col))
                # Check if the cell is a charging cell
                if cell.is_charging_cell():
                    # Calculate the distance from the current location to the charging cell
                    distance_to_cell = self.distance_to(current_location, current_location)
                    # If this cell is closer than the previous cells, update the nearest charging cell
                    if distance_to_cell < min_distance:
                        min_distance = distance_to_cell
                        charging_cell = cell

        # If no charging cell was found return None
        if charging_cell is None:
            return None

        return charging_cell.location

    def get_cheapest_survivor (self, world: World, current_location: Location) -> Location:
        """Finds the closest survivor cell in the world to a given location."""

        tasks = []
        occupied_agents = []
        task_taken = []

        # Loop through all the locations with survivors and amounts
        for goal in self._locs_with_survs_and_amount.keys():
            num_of_survs = self._locs_with_survs_and_amount[goal]
            # Use A* algorithm to check if the goal is reachable from the current location
            is_reachable = self.a_star_path(current_location, goal)
            goal_cell = world.get_cell_at(goal)

            # If the number of survivors is 0 or the goal does not have survivors, skip this goal
            if num_of_survs == 0 or not goal_cell.has_survivors:
                continue

            # If the goal is reachable and has survivors, calculate the distance and add it to the heapq
            if is_reachable and goal_cell.has_survivors:
                distance = self.distance_to(current_location, goal)
                heapq.heappush(tasks, (distance, self._agent.get_agent_id().id, goal))

        # Loop through the tasks and find the closest goal that is not taken by another agent
        while tasks:
            distance, agent_id, goal = heapq.heappop(tasks)
            if agent_id not in occupied_agents and goal not in task_taken:
                return goal

        # If no goal was found, return None
        return None

    def check_leader_status(self) -> None:
        """Checks if the leader's status (alive or dead), otherwise assigns a new leader"""
        # If the agent is not the leader and the round number is greater than 1, check if the leader is alive
        if self._agent.get_round_number() > 1 and self._agent.get_agent_id().id != self._leader_id:
            # Check if the leader is alive
            if not self._alive_agents[self._leader_id - 1]:
                print(f"Leader {self._leader_id} unresponsive.")
                # If leader is unresponsive, find the next alive agent
                for i in range(self.NUM_AGENTS):
                    # if the next agent is alive, assign them as the new leader
                    if self._alive_agents[i]:
                        self._leader_id = i + 1
                        break
                print(f"Agent {self._leader_id} taking over.")

        return None

    # The function below inits the world by checking each cell for survivors and their locations
    def initialize_world(self, world: World) -> None:
        """Initializes the world with the locations of all survivors"""
        # Loop through all cells in the world to find survivors and their locations
        for row in range(world.width):
            for col in range(world.height):
                grid_location = create_location(row, col)
                grid_cell = world.get_cell_at(grid_location)
                # If the cell has survivors add location and the num of survivors to the dict
                if grid_cell.has_survivors:
                    self._locs_with_survs_and_amount[grid_location] = 1

    # This function sends a status message to all agents with the current location and energy level
    def send_status_message(self, current_location: Location) -> None:
        """Sends a status message to the agent with the location and current energy level"""
        # This message contains the current location of the agent (x and y) and its energy level
        message = f"STATUS {current_location.x} {current_location.y} {self._agent.get_energy_level()}"
        # Send the message to all agents
        self._agent.send(SEND_MESSAGE(AgentIDList(), message))

        return None

    # Assigns tasks to available agents based on proximity.
    def leader_assign_tasks(self) -> None:
        """Assigns the tasks to the followers based on the current distance to survivors"""
        tasks = [] # Min-heap of (distance, agent_id, goal) for task assignment prioritization
        occupied_agents = [] # Track which agents are already assigned a task
        task_taken = [] # Track which goals have already been assigned

        # Loop through all agents to determine who is eligible for task assignment
        for agent_id in range(1, self.NUM_AGENTS + 1):
            if not self._alive_agents[agent_id - 1]: # Skip dead agents
                continue

            if agent_id in self._help_agents.keys(): # Skip agents that are already helping others
                continue

            # Check all survivor locations that require help
            for goal in self._locs_with_survs_and_amount.keys():
                num_of_survs = self._locs_with_survs_and_amount[goal]
                agent_location = self._agent_locations[agent_id - 1]
                is_reachable, _ = self.a_star_path(agent_location, goal)

                # Skip goals already completed or already assigned
                if num_of_survs == 0 or goal in self._agent_tasks.values():
                    continue

                # If the agent can reach the goal, add to task list with priority based on distance
                if is_reachable:
                    distance = self.distance_to(agent_location, goal)
                    heapq.heappush(tasks, (distance, agent_id, goal))

        # Assign tasks from the priority queue
        while tasks:
            distance, agent_id, goal = heapq.heappop(tasks)
            # Assign if agent and goal haven't already been taken
            if agent_id not in occupied_agents and goal not in task_taken:
                message = f"MOVE {goal.x} {goal.y}"
                self._agent.send(SEND_MESSAGE(AgentIDList([AgentID(agent_id, 1)]), message)) # Send task to the specific agent
                self._agent_tasks[agent_id] = goal # Record the task assignment
                occupied_agents.append(agent_id)
                task_taken.append(goal)

                # Broadcast assignment to all agents
                alert_everyone = f"SENT {agent_id} {goal.x} {goal.y}"
                self._agent.send(SEND_MESSAGE(AgentIDList(), alert_everyone))
                self._agent_tasks[agent_id] = goal
                print(f"Sent {agent_id} to {goal}")

        return None


    def check_surv_save(self, world: World):
        """checks if an agent has visited a location with survivor and sends a message if survivor is successfully saved."""
        # If the agent has visited locations, pop the last visited location and check if it has survivors
        if self._visited_locations:
            previous_location = self._visited_locations.pop()
            previous_cell = world.get_cell_at(previous_location)
            # If does not have survivors, send a message with the location and energy level and that the survivor was saved
            if not previous_cell.has_survivors:
                message = f"SAVED {previous_location.x} {previous_location.y} {self._agent.get_energy_level()}"
                self._agent.send(SEND_MESSAGE(AgentIDList(), message))
                if self._agent.get_agent_id().id in self._help_agents.keys():
                    self._help_agents.pop(self._agent.get_agent_id().id)

    def current_cell_action(self, current_location: Location, current_cell: Cell) -> bool:
        """Handles the current cell action based on the top layer of the cell"""
        # Check if current cell has survivors, if so, check the top layer of the cell
        if current_cell.has_survivors:
            top_layer = current_cell.get_top_layer()

            # If the top layer is rubble, check if the agent has enough energy and agents to remove it
            if isinstance(top_layer, Rubble):
                agents_required = top_layer.remove_agents
                energy_required = top_layer.remove_energy
                agents_present = current_cell.agent_id_list.size()

                # If more than one agent required, send TEAM_DIG 
                if agents_required > 1:
                    if agents_present >= agents_required:
                        self._alive_agents = [False] * self.NUM_AGENTS
                        return self.send_and_end_turn(TEAM_DIG())
                # If only one agent is required, check if the agent has enough energy to remove the rubble
                else:
                    self._alive_agents = [False] * self.NUM_AGENTS
                    return self.send_and_end_turn(TEAM_DIG())

            elif isinstance(top_layer, Survivor):
                self._visited_locations.add(current_location)
                return self.send_and_end_turn(SAVE_SURV())

        return False


    def handle_at_goal(self, current_location: Location, current_cell: Cell) -> bool:
        """Handles agent behavior upon reaching the goal location: Saves survivor if present, Attempts to clear rubble
        (alone or as a team).Recharges if on a charging cell, Requests help if rubble requires more agents"""
        top_layer = current_cell.get_top_layer()  # Get the top object in the current cell (could be Survivor, Rubble, etc.)

        # If it's a survivor, save them
        if isinstance(top_layer, Survivor):
            self._visited_locations.add(current_location)
            return self.send_and_end_turn(SAVE_SURV())

        # If the top layer is rubble, then check the agents needed to clear (if enough then clear without other agents), if not then send a help request
        elif isinstance(top_layer, Rubble):
            agents_required = top_layer.remove_agents  # checks agents needed to clear
            energy_required = top_layer.remove_energy  # checks energy needed to clear
            agents_present = current_cell.agent_id_list.size()  # checks numbers of agents on current help cell

            # If it needs more than one agent
            if agents_required > 1:
                # Enough agents are present, perform team dig
                if agents_present >= agents_required:
                    self._alive_agents = [False] * self.NUM_AGENTS
                    return self.send_and_end_turn(TEAM_DIG())
                else:
                    # Not enough agents, request help and wait
                    message = f"HELP {current_location.x} {current_location.y} {agents_required} {energy_required}"
                    self._agent.send(SEND_MESSAGE(AgentIDList(), message))
                    self._alive_agents = [False] * self.NUM_AGENTS
                    return self.send_and_end_turn(MOVE(Direction.CENTER))

            else:
                # Only one agent needed, perform dig
                self._alive_agents = [False] * self.NUM_AGENTS
                return self.send_and_end_turn(TEAM_DIG())

        # If on a charging cell, stay and recharge
        elif current_cell.is_charging_cell():
            self._alive_agents = [False] * self.NUM_AGENTS
            return self.send_and_end_turn(SLEEP())

        return None

    def self_assign_goal(self, world: World):
        """Assigns a task to an agent, when the current task has no survivor or charging grid."""

        # Retrieve the current location of the agent
        current_location = self._agent_locations[self._agent.get_agent_id().id - 1]

        # Send a status message to all agens of their location
        message = f"STATUS {current_location.x} {current_location.y} {self._agent.get_energy_level()}"
        self._agent.send(SEND_MESSAGE(AgentIDList(), message))

        # Append all available goals (those that have survivor count greater than 0)
        available_goals = [goal for goal in self._locs_with_survs_and_amount.keys()
                           if self._locs_with_survs_and_amount[goal] > 0]

        # Append all alive agents
        alive_agents = [agent_id for agent_id in range(1, self.NUM_AGENTS + 1)
                        if self._alive_agents[agent_id - 1]]

        # Array to store all tasks
        tasks = []

        # Loop through all alive agents
        for agent_id in alive_agents:
            # Retrieve that agents location
            agent_location = self._agent_locations[agent_id - 1]

            # Loop through all goals
            for goal in available_goals:

                # If the goal does not have a survivor skip it (due to discrepancy through worlds)
                if not world.get_cell_at(goal).has_survivors:
                    continue

                # Check if the goal is reachable
                is_reachable, _ = self.a_star_path(agent_location, goal)

                # Add the task to the array using a min-heap
                if is_reachable:
                    distance = self.distance_to(agent_location, goal)
                    heapq.heappush(tasks, (distance, agent_id, goal))


        assignments = {} # Stores the assigned task to an unique agent
        occupied_agents = set() # Stores the agents that have been given a task
        task_taken = set() # Stores the task that has been assigned

        # While the tasks are present in the array
        while tasks:

            # Pop the task from the heap (will retrieve the task with the smallest distance)
            distance, agent_id, goal = heapq.heappop(tasks)

            # Add this task and agent to the above data structures for tracking purposes
            if agent_id not in occupied_agents and goal not in task_taken:
                assignments[agent_id] = goal
                occupied_agents.add(agent_id)
                task_taken.add(goal)

        # Retrieve the id of the current agent
        my_id = self._agent.get_agent_id().id

        # Check if this agent has been given a task
        if my_id in assignments:

            # Set this task to the agent's current goal
            self._current_goal = assignments[my_id]

            # Alert the agent (itself) to move to this goal for next rounds
            message = f"MOVE {self._current_goal.x} {self._current_goal.y}"
            self._agent.send(SEND_MESSAGE(AgentIDList([AgentID(my_id, 1)]), message))

            # Send a message alerting all agents that this task has been taken
            alert_everyone = f"SENT {my_id} {self._current_goal.x} {self._current_goal.y}"
            self._agent.send(SEND_MESSAGE(AgentIDList(), alert_everyone))
            print(f"Reassigned {my_id} to {self._current_goal}")

        # No task was assigned, stay put
        else:
            self._current_goal = None
            print("No assignment")

