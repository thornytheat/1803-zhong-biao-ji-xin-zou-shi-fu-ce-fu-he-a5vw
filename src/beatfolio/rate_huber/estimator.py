import numpy as np


def train(x,y,censored):
    watch_board = np.column_stack((np.ones(len(x)),x))
    watch_stabilization = np.diag([0.]+[.26]*x.shape[1])
    watch_beta = np.linalg.solve(watch_board.T@watch_board+watch_stabilization,watch_board.T@y)
    for watch_iteration in range(24):
        watch_errors = y-watch_board@watch_beta
        watch_center = np.median(watch_errors)
        delta = max(.55,1.345*1.4826*np.median(np.abs(watch_errors-watch_center)))
        watch_weights = np.minimum(1.,delta/np.maximum(np.abs(watch_errors),1e-10))
        watch_update = np.linalg.solve((watch_board.T*watch_weights)@watch_board+watch_stabilization,watch_board.T@(watch_weights*y))
        if np.max(np.abs(watch_update-watch_beta))<1e-6:
            watch_beta = watch_update
            break
        watch_beta = watch_update
    return lambda matrix: watch_beta[0]+matrix@watch_beta[1:], {'coefficients':watch_beta.tolist(), 'reweighted':int(sum(watch_weights<1)),
                                                     'huber_delta':float(delta),'iterations':watch_iteration+1}
