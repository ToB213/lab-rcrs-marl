package phase0;

import rescuecore2.messages.control.KVTimestep;
import rescuecore2.standard.components.StandardViewer;
import rescuecore2.standard.entities.Road;
import rescuecore2.standard.entities.PoliceForce;
import rescuecore2.worldmodel.EntityID;

public class Phase0Viewer extends StandardViewer {
    @Override
    protected void handleTimestep(KVTimestep step) {
        super.handleTimestep(step);
        var road = (Road) model.getEntity(new EntityID(912));
        var police = (PoliceForce) model.getEntity(new EntityID(1962675462));
        System.out.printf("LIVE step=%d road912=%s policePosition=%s%n", step.getTime(),
            road.isBlockadesDefined() ? road.getBlockades() : "unknown",
            police.isPositionDefined() ? police.getPosition() : "unknown");
    }
}
