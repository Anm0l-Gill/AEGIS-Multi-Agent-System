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
    create_location,
)
from mas.agent import BaseAgent, Brain, AgentController
import heapq


class ExampleAgent(Brain):
    # Store any constants you want to define here
    # Example:
    NUM_AGENTS = 7

    def __init__(self) -> None:
        super().__init__()
        self._agent: AgentController = BaseAgent.get_agent()
        
        # Initalize any variables or data structures here
        # Some potentially useful suggestions:
        self._locs_with_survs_and_amount: dict[Location, int] = {}
        self._visited_locations: set[Location] = set()
        self._agent_locations: dict[int, Location] = {}
        self._current_goal: Location | None = None
        # Could change the dict from a bool to an int to see how many turns an agent needs to sleep
        self._needs_sleep: dict[int, bool] = {}
        # Also can idea to keep track of which agents are performing team dig
        self._perform_team_dig: dict[int, bool] = {}

    @override
    def handle_send_message_result(self, smr: SEND_MESSAGE_RESULT) -> None:
        # This runs whenever a message is recieved by this agent. Messages are recieved one round after they are sent.
        # Figure out some way to identify what the message is about/what info it contains, and process it accordingly.
        # smr.msg stores the string containing the message

        self._agent.log(f"SEND_MESSAGE_RESULT: {smr}")

        msg_list = smr.msg.split()

        # Set initial locations of agents
        if msg_list[0] == "ROUNDONE":
            # Extract the agent ID from the message
            agent_id = int(msg_list[1])
            # Extract the location from the rest of the message
            location_x = int(msg_list[2])
            location_y = int(msg_list[3])
            # Create a Location object from the extracted coordinates.
            location = create_location(location_x, location_y)

            # Store the agent's current location in the agent_locations list
            self._agent_locations[agent_id] = location

            self._agent.log(f"Agent {agent_id} is at location: {location}, and it's round 1 \n\n\n")



        elif msg_list[0] == "MOVE":
            # Extract the location from the rest of the message
            # Remember to convert numbers from a strings to integers
            location_x = int(msg_list[1])
            location_y = int(msg_list[2])
            # Create a Location object from the extracted coordinates.
            location = create_location(location_x, location_y)

            self._current_goal = location

            # Log the received message and the agent's location.
            self._agent.log(f"Agent {self._agent.get_agent_id().id} is heading to location: {location}")


        # Set goal location to the location of the agent asking for help, message format: HELP <agent_id>
        # Ex: "HELP 1" would set the goal to the location of agent 1
        # Also sets perform_team_dig for that agent to True, so that 
        # Could use to ask nearest agent for help
        elif msg_list[0] == "HELP":
            agent_id = int(msg_list[1])

            if agent_id in self._agent_locations:
                help_location = self._agent_locations[agent_id]

                self._current_goal = help_location

                self._perform_team_dig[self._agent.get_agent_id().id] = True

                self._agent.log(f"Agent {self._agent.get_agent_id().id} is helping {agent_id}\n\n")
            

            else: 
                self._agent.log(f"Agent {agent_id} is not in agent locations, may have died or does not exist")

        
        # Set goal to nearest charging station, message format: CHARGE <agent_id>
        # Also sets needs_sleep to True
        # Ex: "CHARGE 1" would set the goal to the nearest charging station for agent 1
        elif msg_list[0] == "CHARGE":
            agent_id = int(msg_list[1])
            world = self.get_world()
          
            current_location = self._agent_locations[agent_id]
            charging_station_location = self.get_nearest_charging_station(world, current_location)

            if charging_station_location is not None:
                self._current_goal = charging_station_location
                # Set specific agent needs sleep to true
                self._needs_sleep[agent_id] = True 
                self._agent.log(f"Agent {agent_id} headed to {charging_station_location} to charge")
            else:
                self._agent.log(f"There are no charging stations available, may not exist")



        else:
            # A message was sent that doesn't match any of our known formats
            self._agent.log(f"Unknown message format: {smr.msg}")

    @override
    def think(self) -> None:
        self._agent.log("Thinking")

        # Examples of how to send a message to other agents.

        # Using AgentIDList() will send the message to all agents in your group
        # Useful for broadcasting information, such as about the world state (e.g. to tell people a survivor was saved) or needing help with a task (e.g. need another agent to help dig this rubble)).
        # self._agent.send(SEND_MESSAGE(AgentIDList(), f"Hello from agent {self._agent.get_agent_id().id}!"))

        if self._agent.get_round_number() == 1:
            # Set spawn location
            message = f"ROUNDONE {self._agent.get_agent_id().id} {self._agent.get_location().x} {self._agent.get_location().y}"
            self._agent.send(SEND_MESSAGE(AgentIDList(), message))

        # Putting in a specific agent ID will send to that agent only (e.g. sending information to a group leader).
        # Here we are telling agent 2 to move to our current location if we are the leader (ID = 1)
        # if self._agent.get_agent_id().id == 1:
        #     message = f"MOVE {self._agent.get_location().x} {self._agent.get_location().y}"
        #     self._agent.send(SEND_MESSAGE(AgentIDList([AgentID(2, 2)]), message))

        # Retrieve the current state of the world.
        world = self.get_world()
        if world is None:
            self.send_and_end_turn(MOVE(Direction.CENTER))
            return

        # Fetch the cell at the agent’s current location. If the location is outside the world’s bounds,
        # return a default move action and end the turn.
        current_cell = world.get_cell_at(self._agent.get_location())
        if current_cell is None:
            self.send_and_end_turn(MOVE(Direction.CENTER))
            return
        
        # IDEA ON HOW TO HANDLE SLEEP, ALSO NEEDS TO CALC HOW MUCH SLEEP IS NEEDED AT SOME POINT ETC.
        #------------------------------------------------
        # if self._agent.get_agent_id().id in self._needs_sleep and self._needs_sleep[self._agent.get_agent_id().id] == True and current_cell.is_charging_cell():
        #     # If the agent needs to sleep and is at a charging cell, send a command to charge and end the turn.
        #     self.send_and_end_turn(SLEEP())
        #     self._needs_sleep[self._agent.get_agent_id().id] = False
        #     return
        #------------------------------------------------

      
        # Get the top layer at the agent’s current location.
        top_layer = current_cell.get_top_layer()

        # Here could determine if there is rubble above survivior attempts, it, if needs help makes call for help,
        # and sets itself to perform team dig.
        #---------------------------------
        # if isinstance(top_layer, Rubble):
        #     if team dig: 
        #         check if other agent is there yet, if not, wait, 
        #     elif can clear rubble 
        #         if can clear the rubble do it yourself 
        #     elif cant clear rubble 
        #         call for assistance
        #         set team dig to true
        #---------------------------------



        # If a survivor is present, save it and end the turn.
        if isinstance(top_layer, Survivor):
            self.send_and_end_turn(SAVE_SURV())
            # return is used after EVERY send_and_end_turn method call to "end turn early". This is so only 1 command is sent to aegis, meaning only 1 command is processed.
            # If 2+ commands are sent, only the last will be processed, leading to potentially unexpected behaviour from your agent(s).
            return

        # If rubble is present, try to clear it and end the turn.
        if isinstance(top_layer, Rubble):
            self.send_and_end_turn(TEAM_DIG())
            return


        # Additional logic can be added here (or anywhere), such as choosing which direction to move to based on lots of different factors!
        # You can make decisions using data you have learned through messages and stored in your data structures above
        # e.g. if you are the leader, you can find the closest agent to a survivor and tell that agent to go save them

        # Default action: Move the agent north if no other specific conditions are met. (you probably never want your code to reach here)
        self.send_and_end_turn(MOVE(Direction.NORTH))

    def send_and_end_turn(self, command: AgentCommand):
        """Send a command and end your turn."""
        self._agent.log(f"SENDING {command}")
        self._agent.send(command)
        self._agent.send(END_TURN())

    def a_star_path(self, start_location: Location, goal_location: Location) -> Direction:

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

            if next_cell.has_survivors:
                next_location = next_path[1]
                next_direction = start_location.direction_to(next_location)
                print(f"Next Location: {next_location}")
                return next_direction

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

        return Direction.CENTER

    def chebyshev_distance(self, location1, location2):
        return max(abs(location1.x - location2.x), abs(location1.y - location2.y))

    def get_nearest_charging_station(self, world, current_location):
        # Find the nearest charging station from the current location
        min_distance = float('inf')
        charging_cell = None
        for row in world.get_world_grid():
            for cell in row:
                if cell.is_charging_cell():
                    distance_to_cell = current_location.distance_to(cell.location)
                    self._agent.log(f"charging celllll")
                    if distance_to_cell < min_distance:
                        min_distance = distance_to_cell
                        charging_cell = cell
        if charging_cell is None:
                    return None
        else:
            return charging_cell.location