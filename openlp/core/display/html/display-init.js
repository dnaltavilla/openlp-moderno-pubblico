/*jshint esversion: 9 */
// How long the words wait for the picture of their theme, in milliseconds
const PICTURE_PATIENCE = 1000;

class CommunicationBridge {
    constructor() {
        this.target = null;
        this.initOptions = null;
        // What has to wait for the picture of a theme, or null when nothing waits
        this.waitingActions = null;
    }

    requestAction(action, ...values) {
        if (this.waitingActions) {
            this.waitingActions.push([action, values]);
            return undefined;
        }
        const picture = action == 'setTextSlides' && this.target && this.target.getMissingPicture &&
            this.target.getMissingPicture();
        if (picture) {
            // Without this the words are seen for a moment without anything behind them. What was there before stays.
            const waitingActions = this.waitingActions = [[action, values]];
            const goOn = () => {
                if (this.waitingActions === waitingActions) {
                    this.finishWaiting();
                }
            };
            picture.then(goOn, goOn);
            setTimeout(goOn, PICTURE_PATIENCE);
            return undefined;
        }
        return this._doAction(action, ...values);
    }

    /**
     * Do something at once, after everything which was asked for before. This is for who needs the answer.
     */
    requestActionNow(action, ...values) {
        this.finishWaiting();
        return this._doAction(action, ...values);
    }

    /**
     * Do what has waited, in the same order
     */
    finishWaiting() {
        const actions = this.waitingActions || [];
        this.waitingActions = null;
        actions.forEach(([action, values]) => this._doAction(action, ...values));
    }

    _doAction(action, ...values) {
        if (action == 'init') {
            this.initOptions = (values && values[0]) || null;
        }

        let returnValue;
        if (this.target) {
            returnValue = this.target._handleNativeCall(action, ...values);
        }

        if (action == 'init') {
            this._onInitialized();
        }

        return returnValue;
    }

    requestActionAsync(action, returnEvent, ...values) {
        this.finishWaiting();
        let returnValue;
        if (this.target) {
            returnValue = this.target._handleNativeCall(action, ...values);
        }

        if (returnValue && ('then' in returnValue)) {
            returnValue.then((value) => {
                this._dispatchEvent(returnEvent, value || {});
            });
        } else {
            this._dispatchEvent(returnEvent, returnValue || {});
        }

        return returnValue;
    }
    
    setDisplayTarget(newTarget) {
        this.target = newTarget;
        if (this.initOptions) {
            this.target._handleNativeCall('init', ...[this.initOptions]);
            this._onInitialized();
        }
    }

    isReady() {
        return !!this.target;
    }

    pleaseRepaint() {
        if (window.displayWatcher) {
            return window.displayWatcher.pleaseRepaint();
        }
    }

    _onInitialized() {
        if (window.displayWatcher) {
            window.displayWatcher.setInitialised(true);
        }
    }

    _dispatchEvent(eventName, eventParameter) {
        if (window.displayWatcher) {
            window.displayWatcher.dispatchEvent(eventName, eventParameter || {});
        }
    }
}

function initNativeHandlerIfAvailable() {
    if (window.QWebChannel) {
        // Means we're running inside OpenLP
        new window.QWebChannel(window.qt.webChannelTransport, (channel) => {
            window.displayWatcher = channel.objects.displayWatcher;

            // Defining window title as exposed by OpenLP
            (window.displayWatcher.getWindowTitle || (() => Promise.resolve('')))()
                .then((windowTitle) => {
                    if (windowTitle) {
                        const titleTag = document.head.getElementsByTagName('title')[0];
                        if (titleTag) {
                            titleTag.innerText = `${titleTag.innerText} (${windowTitle})`;
                        }
                    }
                });

        });
    }
}

window.initCommunicationBridge = () => {
    initNativeHandlerIfAvailable();
    var communicationBridge = new CommunicationBridge();
    window.communicationBridge = communicationBridge;
    window.requestAction = communicationBridge.requestAction.bind(communicationBridge);
    window.requestActionNow = communicationBridge.requestActionNow.bind(communicationBridge);
    window.requestActionAsync = communicationBridge.requestActionAsync.bind(communicationBridge);
    window.isReady = communicationBridge.isReady.bind(communicationBridge);
};