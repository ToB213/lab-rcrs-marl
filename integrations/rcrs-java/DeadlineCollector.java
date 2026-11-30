package rcrsmarl;

import java.util.ArrayList;
import java.util.Collection;
import java.util.List;
import java.util.concurrent.TimeUnit;
import kernel.AgentProxy;
import kernel.CommandCollector;
import rescuecore2.config.Config;
import rescuecore2.messages.Command;
import rescuecore2.standard.entities.PoliceForce;
import rescuecore2.standard.entities.FireBrigade;
import rescuecore2.standard.entities.AmbulanceTeam;
import rescuecore2.standard.messages.*;

public class DeadlineCollector implements CommandCollector {
    @Override
    public void initialise(Config config) {}

    private boolean action(Command command) {
        return command instanceof AKMove || command instanceof AKRest
            || command instanceof AKClear || command instanceof AKClearArea
            || command instanceof AKRescue || command instanceof AKLoad || command instanceof AKUnload;
    }

    @Override
    public Collection<Command> getAgentCommands(Collection<AgentProxy> agents, int step)
        throws InterruptedException {
        // The first batched action may wait for a peer that is still resetting.
        long standard = Long.getLong("rcrsmarl.actionSeconds", 3L);
        long timeout = step == 4 ? Long.getLong("rcrsmarl.firstActionSeconds", standard) : standard;
        long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(timeout);
        boolean rescueChain = agents.stream().anyMatch(a -> a.getControlledEntity() instanceof FireBrigade);
        while (true) {
            List<Command> commands = new ArrayList<>();
            List<String> missing = new ArrayList<>();
            for (var agent : agents) {
                var current = agent.getAgentCommands(step);
                commands.addAll(current);
                var human = agent.getControlledEntity();
                if (step > 3 && (human instanceof PoliceForce
                    || rescueChain && (human instanceof FireBrigade || human instanceof AmbulanceTeam))
                    && current.stream().noneMatch(this::action)) {
                    missing.add(agent.getControlledEntity().getID().toString());
                }
            }
            if (missing.isEmpty()) return commands;
            if (System.nanoTime() >= deadline) {
                System.out.printf("RCRS_DEADLINE step=%d missing=%s%n", step, missing);
                return commands;
            }
            Thread.sleep(10);
        }
    }
}
