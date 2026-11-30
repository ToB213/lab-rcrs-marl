package rcrsmarl;

import java.util.Collection;
import rescuecore2.messages.Command;
import rescuecore2.worldmodel.ChangeSet;
import sample.SampleCivilian;

/** Stationary target for the fixed rescue-access experiment. */
public class FixedCivilian extends SampleCivilian {
    @Override
    protected void think(int time, ChangeSet changed, Collection<Command> heard) {
        sendRest(time);
    }
}
