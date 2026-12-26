<?php
// SPDX-License-Identifier: MIT

use MediaWiki\Config\ServiceOptions;
use MediaWiki\Extension\NovaWebhook\Tests\Doubles\MockRequestFactory;
use MediaWiki\Logger\LoggerFactory;
use MediaWiki\Registration\ExtensionRegistry;

require_once __DIR__ . '/doubles/MockRequest.php';
require_once __DIR__ . '/doubles/MockRequestFactory.php';

/**
 * @group Database
 * @coversNothing
 */
class ArchiveSmokeTest extends MediaWikiIntegrationTestCase {
    public function testInstalledArchiveSendsStructuredEvent(): void {
        $this->assertTrue(ExtensionRegistry::getInstance()->isLoaded('NovaWebhook'));
        $this->assertFileDoesNotExist(MW_INSTALL_PATH . '/extensions/NovaWebhook/tests');
        $this->overrideConfigValue('NovaWebhookEndpoints', [
            ['url' => 'https://events.example.test/archive', 'format' => 'json'],
        ]);
        $services = $this->getServiceContainer();
        $factory = new MockRequestFactory(
            new ServiceOptions(MockRequestFactory::CONSTRUCTOR_OPTIONS, $services->getMainConfig()),
            LoggerFactory::getInstance('http')
        );
        $this->setService('HttpRequestFactory', $factory);
        $status = $this->editPage('ArchiveInstallationProof', 'Installed archive content');
        $this->assertStatusGood($status);
        $requests = $factory->getCaptured();
        $this->assertCount(1, $requests);
        $payload = json_decode($requests[0]['options']['postData'], true, 512, JSON_THROW_ON_ERROR);
        $this->assertSame('page.created', $payload['event']);
        $this->assertSame('PageSaveComplete', $payload['hook']);
        $this->assertSame('https://events.example.test/archive', $requests[0]['url']);
    }
}
