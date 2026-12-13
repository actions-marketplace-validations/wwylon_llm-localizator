<?php

namespace LlmLocalizator\Symfony;

use LlmLocalizator\Symfony\Command\LlmCommand;
use LlmLocalizator\Symfony\Command\StatusCommand;
use LlmLocalizator\Symfony\Command\TranslateCommand;
use LlmLocalizator\Symfony\Command\ValidateCommand;
use Symfony\Component\Config\Definition\Configurator\DefinitionConfigurator;
use Symfony\Component\DependencyInjection\ContainerBuilder;
use Symfony\Component\DependencyInjection\Loader\Configurator\ContainerConfigurator;
use Symfony\Component\HttpKernel\Bundle\AbstractBundle;

use function Symfony\Component\DependencyInjection\Loader\Configurator\service;

class LlmLocalizatorBundle extends AbstractBundle
{
    public function configure(DefinitionConfigurator $definition): void
    {
        $definition->rootNode()
            ->children()
                ->scalarNode('binary')->defaultValue('llm-localizator')->end()
                ->integerNode('timeout')->defaultValue(3600)->min(1)->end()
            ->end();
    }

    public function loadExtension(array $config, ContainerConfigurator $container, ContainerBuilder $builder): void
    {
        $services = $container->services();
        $services->set(Runner::class)->args([$config['binary'], $config['timeout'], '%kernel.project_dir%']);
        foreach ([LlmCommand::class, StatusCommand::class, ValidateCommand::class, TranslateCommand::class] as $command) {
            $services->set($command)->args([service(Runner::class)])->tag('console.command');
        }
    }
}
