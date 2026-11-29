package rcrsmarl;

import java.util.TreeMap;
import java.util.TreeSet;
import java.util.stream.Collectors;
import rescuecore2.messages.control.KVTimestep;
import rescuecore2.standard.components.StandardViewer;
import rescuecore2.standard.entities.PoliceForce;
import rescuecore2.standard.entities.Road;
import rescuecore2.standard.messages.*;

public class StateViewer extends StandardViewer {
    @Override
    protected void handleTimestep(KVTimestep step) {
        super.handleTimestep(step);
        var police = new TreeMap<Integer, Integer>();
        var roads = new TreeMap<Integer, Integer>();
        for (var entity : model.getAllEntities()) {
            int id = entity.getID().getValue();
            if (entity instanceof PoliceForce agent) {
                police.put(id, agent.isPositionDefined() ? agent.getPosition().getValue() : -1);
            } else if (entity instanceof Road road) {
                roads.put(id, road.isBlockadesDefined() ? road.getBlockades().size() : -1);
            }
        }
        var accepted = new TreeSet<Integer>();
        for (var command : step.getCommands()) {
            if (command instanceof AKMove || command instanceof AKClear
                    || command instanceof AKClearArea || command instanceof AKRest) {
                int id = command.getAgentID().getValue();
                if (police.containsKey(id)) accepted.add(id);
            }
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
