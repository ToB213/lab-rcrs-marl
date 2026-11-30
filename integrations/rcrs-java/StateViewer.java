package rcrsmarl;

import java.util.ArrayList;
import java.util.TreeMap;
import java.util.TreeSet;
import java.util.stream.Collectors;
import rescuecore2.messages.control.KVTimestep;
import rescuecore2.standard.components.StandardViewer;
import rescuecore2.standard.entities.PoliceForce;
import rescuecore2.standard.entities.AmbulanceTeam;
import rescuecore2.standard.entities.Civilian;
import rescuecore2.standard.entities.FireBrigade;
import rescuecore2.standard.entities.Blockade;
import rescuecore2.standard.entities.Road;
import rescuecore2.standard.messages.*;

public class StateViewer extends StandardViewer {
    @Override
    protected void handleTimestep(KVTimestep step) {
        super.handleTimestep(step);
        var police = new TreeMap<Integer, Integer>();
        var roads = new TreeMap<Integer, Integer>();
        var ambulance = new TreeMap<Integer, Integer>();
        var civilian = new TreeMap<Integer, Integer>();
        FireBrigade fire = null;
        Civilian rescueTarget = null;
        for (var entity : model.getAllEntities()) {
            int id = entity.getID().getValue();
            if (entity instanceof PoliceForce agent) {
                police.put(id, agent.isPositionDefined() ? agent.getPosition().getValue() : -1);
            } else if (entity instanceof AmbulanceTeam team) {
                ambulance.put(id, team.isPositionDefined() ? team.getPosition().getValue() : -1);
            } else if (entity instanceof FireBrigade team) {
                fire = team;
            } else if (entity instanceof Civilian casualty) {
                rescueTarget = casualty;
                civilian.put(id, casualty.isPositionDefined() ? casualty.getPosition().getValue() : -1);
            } else if (entity instanceof Road road) {
                roads.put(id, road.isBlockadesDefined() ? road.getBlockades().size() : -1);
            }
        }
        if (step.getTime() == 1) {
            var edges = new ArrayList<String>();
            for (int id : roads.keySet()) {
                var road = (Road) model.getEntity(new rescuecore2.worldmodel.EntityID(id));
                for (var neighbour : road.getNeighbours()) {
                    int other = neighbour.getValue();
                    if (id < other && roads.containsKey(other)) edges.add(id + ":" + other);
                }
            }
            if (!edges.isEmpty()) System.out.println("RCRS_GRAPH " + String.join(",", edges));
        }
        var accepted = new TreeSet<Integer>();
        for (var command : step.getCommands()) {
            if (command instanceof AKMove || command instanceof AKClear
                    || command instanceof AKClearArea || command instanceof AKRest) {
                int id = command.getAgentID().getValue();
                if (police.containsKey(id)) accepted.add(id);
            }
        }
        if (!ambulance.isEmpty()) {
            var costs = new TreeMap<Integer, Integer>();
            for (int id : roads.keySet()) {
                var road = (Road) model.getEntity(new rescuecore2.worldmodel.EntityID(id));
                int cost = road.isBlockadesDefined() ? 0 : -1;
                if (cost == 0) {
                    for (var blockadeID : road.getBlockades()) {
                        var entity = model.getEntity(blockadeID);
                        if (!(entity instanceof Blockade blockade) || !blockade.isRepairCostDefined()) {
                            cost = -1;
                            break;
                        }
                        cost += blockade.getRepairCost();
                    }
                }
                costs.put(id, cost);
            }
            System.out.printf("RCRS_REPAIR %d %s%n", step.getTime(), encode(costs));
            for (var command : step.getCommands()) {
                int id = command.getAgentID().getValue();
                if (police.containsKey(id)) {
                    System.out.printf("RCRS_POLICE_COMMAND %d %d %s %s%n", step.getTime(), id,
                        command.getClass().getSimpleName(), command);
                }
            }
            System.out.printf("RCRS_RESCUE %d %s %s%n", step.getTime(), encode(ambulance), encode(civilian));
        }
        if (fire != null && rescueTarget != null && ambulance.size() == 1 && civilian.size() == 1) {
            System.out.printf("RCRS_CHAIN %d %d %d %d %d %d %d%n", step.getTime(),
                fire.getPosition().getValue(), ambulance.firstKey(), ambulance.firstEntry().getValue(),
                rescueTarget.getPosition().getValue(), rescueTarget.getBuriedness(), rescueTarget.getHP());
        }
        System.out.printf("RCRS_STATE %d %s %s %s%n", step.getTime(),
            encode(police), encode(roads),
            accepted.stream().map(Object::toString).collect(Collectors.joining(",")));
    }

    private String encode(TreeMap<Integer, Integer> values) {
        return values.entrySet().stream().map(e -> e.getKey() + ":" + e.getValue())
            .collect(Collectors.joining(","));
    }
}
